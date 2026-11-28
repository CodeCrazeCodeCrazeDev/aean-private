"""Optional modality encoders feeding the K3-style backbone.

These are small LOCAL reference encoders -- AEAN's stand-in for K3's
MoonViT-V2 stack, not a reproduction of it. Images are patch-embedded and
self-attended; audio mel-spectrograms go through a conv stack; video is
sampled frames through the image encoder plus temporal pooling. Each
modality produces cfg.media_tokens tokens appended to the token stream
alongside the typed-state tokens.

Encoders exist only when cfg.media_encoders is True, so default models and
checkpoints are unchanged.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class _AttnPool(nn.Module):
    """Learned-query pooling: n_out queries cross-attend over token reps."""

    def __init__(self, d: int, n_out: int):
        super().__init__()
        self.queries = nn.Parameter(torch.randn(n_out, d) * 0.02)
        self.k = nn.Linear(d, d, bias=False)
        self.v = nn.Linear(d, d, bias=False)
        self.o = nn.Linear(d, d, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B,S,D) -> (B,n_out,D)
        k, v = self.k(x), self.v(x)
        w = torch.softmax(self.queries @ k.transpose(-1, -2) / x.shape[-1] ** .5,
                          dim=-1)
        return self.o(w @ v)


class ImageEncoder(nn.Module):
    """Patch embed + two self-attention layers + learned-query pooling.

    img: (B,3,H,W). H,W must be multiples of cfg.media_patch.
    """

    def __init__(self, cfg):
        super().__init__()
        d, p = cfg.d_model, cfg.media_patch
        self.patch = p
        self.embed = nn.Conv2d(3, d, p, stride=p, bias=True)
        self.pos = nn.Parameter(torch.randn(1, 512, d) * 0.02)  # <=512 patches
        self.attn1 = nn.MultiheadAttention(d, 4, batch_first=True)
        self.attn2 = nn.MultiheadAttention(d, 4, batch_first=True)
        self.norm = nn.LayerNorm(d)
        self.ffn = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(),
                                 nn.Linear(4 * d, d))
        self.pool = _AttnPool(d, cfg.media_tokens)

    def forward(self, img: torch.Tensor) -> torch.Tensor:
        B = img.shape[0]
        if img.ndim != 4:
            raise ValueError('image input must be (batch, channels, H, W)')
        if img.shape[2] % self.patch or img.shape[3] % self.patch:
            raise ValueError('image dims must be multiples of media_patch')
        t = self.embed(img).flatten(2).transpose(1, 2)      # (B,S,D)
        if t.shape[1] > self.pos.shape[1]:
            raise ValueError('image produces more patches than supported')
        t = t + self.pos[:, :t.shape[1]]
        t = t + self.attn1(t, t, t, need_weights=False)[0]
        t = self.norm(t)
        t = t + self.attn2(t, t, t, need_weights=False)[0]
        t = self.norm(t + self.ffn(t))
        return self.pool(t)


class AudioEncoder(nn.Module):
    """Mel-spectrogram encoder: (B, n_mels, T) -> conv stack -> tokens."""

    def __init__(self, cfg):
        super().__init__()
        d = cfg.d_model
        self.conv = nn.Sequential(
            nn.Conv1d(64, d, 5, stride=2, padding=2), nn.GELU(),
            nn.Conv1d(d, d, 5, stride=2, padding=2), nn.GELU())
        self.norm = nn.LayerNorm(d)
        self.pool = _AttnPool(d, cfg.media_tokens)

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        if mel.ndim != 3:
            raise ValueError('audio input must be (batch, n_mels, frames)')
        if mel.shape[1] != 64:
            raise ValueError('audio input must be 64-bin mel spectrograms')
        t = self.conv(mel).transpose(1, 2)                  # (B,S,D)
        return self.pool(self.norm(t))


class MediaStack(nn.Module):
    """Routes a media dict through the available encoders and concatenates
    the resulting token blocks.

    media keys:
      'image' (B,3,H,W) or (B,N,3,H,W)  -> image tokens (per image, max 1)
      'audio' (B,64,T)                  -> audio tokens
      'video' (B,F,3,H,W)               -> frame-mean image tokens
    """

    def __init__(self, cfg):
        super().__init__()
        self.image = ImageEncoder(cfg)
        self.audio = AudioEncoder(cfg)
        self.n_tokens = cfg.media_tokens
        # Optional REAL MoonViT-V2 path: set cfg.moonvit_path to a
        # filtered safetensors file (scripts/download_moonvit.py). Loaded
        # lazily on first media call -- pretrained vision in, UNTRAINED
        # adapter out when d_model != 7168.
        self._moonvit_path = getattr(cfg, "moonvit_path", None)
        self._moonvit = None

    def _moonvit_tokens(self, vid_or_img: torch.Tensor,
                        grid_thws: torch.Tensor) -> torch.Tensor:
        if self._moonvit is None:
            from .moonvit import load_moonvit
            self._moonvit = load_moonvit(self._moonvit_path,
                                         out_dim=self.image.pool.o.in_features)
            self._moonvit.eval()
        return self._moonvit(vid_or_img, grid_thws)

    def forward(self, media: dict, batch: int) -> torch.Tensor:
        blocks = []
        use_vit = self._moonvit_path is not None
        if "image" in media:
            img = media["image"]
            if img.ndim == 5:                              # (B,N,3,H,W)
                img = img[:, 0]                            # first image only
            if use_vit:
                B, C, H, W = img.shape
                p = self._moonvit.patch_size if self._moonvit else 14
                gh, gw = H // p, W // p
                patches = F.unfold(img, p, stride=p).transpose(1, 2) \
                    .reshape(-1, 3, p, p)
                blocks.append(self._moonvit_tokens(
                    patches, torch.tensor([[1, gh, gw]])))
            else:
                blocks.append(self.image(img))
        if "video" in media:
            vid = media["video"]
            if vid.ndim != 5:
                raise ValueError('video input must be (batch,frames,3,H,W)')
            B, F_, C, H, W = vid.shape
            if use_vit:
                p = self._moonvit.patch_size if self._moonvit else 14
                gh, gw = H // p, W // p
                patches = F.unfold(
                    vid.reshape(B * F_, C, H, W), p, stride=p
                ).transpose(1, 2).reshape(-1, 3, p, p)
                blocks.append(self._moonvit_tokens(
                    patches, torch.tensor([[F_, gh, gw]])))
            else:
                frames = self.image.embed(
                    vid.reshape(B * F_, C, H, W)).flatten(2).mean(-1)
                # (B,F_,D) per-frame vectors -> the attention pool emits
                # media_tokens DISTINCT tokens over the frame sequence.
                # The old mean-over-frames + expand fed the pool n_tokens
                # copies of one vector, so every emitted token was
                # identical (measured pairwise diff = 0.0) and the whole
                # temporal dimension was discarded.
                blocks.append(self.image.pool(frames.view(B, F_, -1)))
        if "audio" in media:
            blocks.append(self.audio(media["audio"]))
        if not blocks:
            raise ValueError('media dict has no image/audio/video entries')
        out = torch.cat(blocks, dim=1)
        if out.shape[0] != batch:
            raise ValueError('media batch must match token batch')
        return out
