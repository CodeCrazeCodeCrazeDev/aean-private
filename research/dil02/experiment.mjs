// # DIL02 frozen exploratory protocol
// Parent DIL01 10cda14. Candidate: 18→16 tanh→1 quantile MLP (321 parameters), five seeds 11,23,37,51,73. Compare 28-day empirical q80, weekday last-eight q80, 30-NN q80, ridge with in-sample residual q80, linear quantile regression, and mean MLP with in-sample residual q80 ablation. Cost 4*shortfall+excess; actual counts are rentals, not latent demand or actual capacity costs. 14 observed daily lags and deterministic weekly/annual calendar sin/cos; no same-day outcomes or observed future weather. Fit from 2011-01-15 to June 30 2012; refit expanding every 28 days; 2012-07-01 to 2012-12-31 sequential evaluation with past observations only. Train-only scaling. 200 full batch Adam epochs lr .01, L2 .001; fixed hyperparameters. No holdout tuning. Primary candidate must cut cost >=10% versus EACH of five non-neural baselines, lower endpoint of paired circular 14-day block bootstrap 99% interval >0 for each (5000 samples; approximate Bonferroni 5 comparisons), and not increase mean shortage vs strongest cost baseline. Gate is exploratory, not ratified or blinded; full AEAN controller, pretrained and independent validation not run. Proxy task only. Public mirror file blob d39017f2f1ad2e70a4a854d17aada04d45608575, source Fanaee-T & Gama, UCI Bike Sharing, DOI 10.24432/C5W894, CC BY 4.0, https://archive.ics.uci.edu/dataset/275/bike-sharing-dataset. Mirror https://github.com/danwild/bike-share-prediction/blob/master/Bike-Sharing-Dataset/day.csv. Derived features and cost model are modifications. Original UCI bytes not independently retrieved. Research inspiration Ban & Rudin 2019 DOI 10.1287/opre.2018.1757. No external actions or cost.
function experiment(csv){
 const lines=csv.trim().split(/\r?\n/), rows=lines.slice(1).map(l=>l.split(","));
 if(rows.length!==731||rows.some((r,i)=>+r[0]!==i+1||+r[13]+ +r[14]!==+r[15]||Date.parse(r[1])!==Date.UTC(2011,0,1)+i*86400000))throw Error("data validation");
 const y=rows.map(r=>+r[15]/5000), dates=rows.map(r=>r[1]), start=dates.indexOf("2012-07-01"), q=.8, lag=14;
 const quant=(a,p=q)=>{const s=a.slice().sort((a,b)=>a-b);return s[Math.max(0,Math.min(s.length-1,Math.ceil(p*s.length)-1))]};
 const mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
 const rng=seed=>()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const X=y.map((_,i)=>i<lag?null:[...Array.from({length:lag},(_,j)=>y[i-1-j]),Math.sin(2*Math.PI*i/7),Math.cos(2*Math.PI*i/7),Math.sin(2*Math.PI*i/365.25),Math.cos(2*Math.PI*i/365.25)]);
 const d=X[lag].length;
 const clip=x=>Math.max(0,x);
 function train(xs,ys,hidden,level,seed){
  const rand=rng(seed), p=hidden?(d+1)*hidden+hidden+1:d+1;
  const w=Array.from({length:p},()=> (rand()-.5)*.2), m=Array(p).fill(0),v=m.slice();
  const pred=(x,gr=null,target=0)=>{let o=w[p-1], h=[];
    if(hidden){for(let j=0;j<hidden;j++){let z=w[j*(d+1)+d];for(let k=0;k<d;k++)z+=w[j*(d+1)+k]*x[k];h[j]=Math.tanh(z);o+=w[(d+1)*hidden+j]*h[j]}}
    else for(let k=0;k<d;k++)o+=w[k]*x[k];
    if(gr){let e=level===null?2*(o-target):o>=target?1-level:-level;gr[p-1]+=e;if(hidden){for(let j=0;j<hidden;j++){let b=(d+1)*hidden+j;gr[b]+=e*h[j];let z=e*w[b]*(1-h[j]*h[j]);for(let k=0;k<d;k++)gr[j*(d+1)+k]+=z*x[k];gr[j*(d+1)+d]+=z}}else for(let k=0;k<d;k++)gr[k]+=e*x[k];}return o;};
  for(let epoch=1;epoch<=200;epoch++){let gr=Array(p).fill(0);for(let i=0;i<xs.length;i++)pred(xs[i],gr,ys[i]);for(let j=0;j<p;j++){let g=gr[j]/xs.length+.001*w[j];m[j]=.9*m[j]+.1*g;v[j]=.999*v[j]+.001*g*g;w[j]-=.01*(m[j]/(1-.9**epoch))/(Math.sqrt(v[j]/(1-.999**epoch))+1e-8);}}
  return {predict:x=>pred(x),weights:w};
 }
 function ridge(xs,ys){
  const n=d+1,A=Array.from({length:n},()=>Array(n+1).fill(0));for(let i=0;i<xs.length;i++){let z=[...xs[i],1];for(let j=0;j<n;j++){for(let k=0;k<n;k++)A[j][k]+=z[j]*z[k];A[j][n]+=z[j]*ys[i];}}
  for(let j=0;j<d;j++)A[j][j]+=1;for(let j=0;j<n;j++){let b=j;for(let k=j+1;k<n;k++)if(Math.abs(A[k][j])>Math.abs(A[b][j]))b=k;[A[j],A[b]]=[A[b],A[j]];let z=A[j][j];for(let k=j;k<=n;k++)A[j][k]/=z;for(let i=0;i<n;i++)if(i!==j){z=A[i][j];for(let k=j;k<=n;k++)A[i][k]-=z*A[j][k];}}
  const w=A.map(a=>a[n]);return x=>w[d]+x.reduce((s,z,j)=>s+z*w[j],0);
 }
 const names=["rolling28","weekday8","knn30","ridge_residual","linear_quantile","mlp_mean_residual","mlp_quantile"], seeds=[11,23,37,51,73], records=[], checkpoints=[];
 let models, fitEnd;
 for(let i=start;i<y.length;i++){
  if((i-start)%28===0){
   fitEnd=i;const xs0=X.slice(lag,i),ys=y.slice(lag,i);const mu=X[lag].map((_,j)=>mean(xs0.map(x=>x[j]))),sd=mu.map((u,j)=>Math.sqrt(mean(xs0.map(x=>(x[j]-u)**2)))||1);
   const scale=x=>x.map((z,j)=>(z-mu[j])/sd[j]);const xs=xs0.map(scale);
   const r=ridge(xs,ys),offset=quant(ys.map((z,j)=>z-r(xs[j])));
   const lin=train(xs,ys,0,q,11);
   const qm=seeds.map(s=>train(xs,ys,16,q,s));
   const mm=seeds.map(s=>train(xs,ys,16,null,s));const mp=x=>mean(mm.map(m=>m.predict(x)));const mo=quant(ys.map((z,j)=>z-mp(xs[j])));
   models={scale,xs,ys,r,offset,lin,qm,mm,mp,mo};
   checkpoints.push({fit_end_exclusive:dates[i],n:ys.length,mu,sd,linear:lin.weights,quantile:qm.map(m=>m.weights),mean:mm.map(m=>m.weights),mean_offset:mo});
  }
  const z=models.scale(X[i]);const nn=models.xs.map((x,j)=>({j,dist:x.reduce((s,v,k)=>s+(v-z[k])**2,0)})).sort((a,b)=>a.dist-b.dist).slice(0,30);
  const p=[quant(y.slice(i-28,i)),quant(Array.from({length:8},(_,j)=>y[i-7*(j+1)])),quant(nn.map(x=>models.ys[x.j])),models.r(z)+models.offset,models.lin.predict(z),models.mp(z)+models.mo,mean(models.qm.map(m=>m.predict(z)))].map(v=>Math.round(5000*clip(v)));
  records.push({date:dates[i],fit_end_exclusive:dates[fitEnd],actual:Math.round(y[i]*5000),pred:Object.fromEntries(names.map((n,j)=>[n,p[j]]))});
 }
 function stats(n){let under=records.map(r=>Math.max(0,r.actual-r.pred[n])),over=records.map(r=>Math.max(0,r.pred[n]-r.actual));return {cost:4*mean(under)+mean(over),shortage:mean(under),excess:mean(over),coverage:mean(records.map(r=>+(r.pred[n]>=r.actual)))};}
 const metrics=Object.fromEntries(names.map(n=>[n,stats(n)]));const candidate="mlp_quantile",baselines=names.slice(0,5);
 const costs=(r,n)=>4*Math.max(0,r.actual-r.pred[n])+Math.max(0,r.pred[n]-r.actual);
 const comparisons=Object.fromEntries(baselines.map(n=>{let delta=records.map(r=>costs(r,n)-costs(r,candidate)),samples=[],rand=rng(812);for(let k=0;k<5000;k++){let s=0,count=0;while(count<delta.length){let ix=Math.floor(rand()*delta.length);for(let j=0;j<14&&count<delta.length;j++,count++)s+=delta[(ix+j)%delta.length];}samples.push(s/delta.length);}samples.sort((a,b)=>a-b);return[n,{relative_reduction:mean(delta)/metrics[n].cost,delta:mean(delta),ci99:[samples[25],samples[4974]]}];}));
 const strongest=baselines.slice().sort((a,b)=>metrics[a].cost-metrics[b].cost)[0];
 const gate=baselines.every(n=>comparisons[n].relative_reduction>=.1&&comparisons[n].ci99[0]>0)&&metrics[candidate].shortage<=metrics[strongest].shortage;
 return {protocol:"AEAN-DIL02-v1",dataset_rows:rows.length,eval_start:dates[start],eval_end:dates.at(-1),eval_n:records.length,metrics,comparisons,strongest,proxy_gate:gate,records,checkpoints};
}
import fs from 'node:fs';
const result=experiment(fs.readFileSync(process.argv[2], 'utf8'));
fs.writeFileSync(process.argv[3]||'dil02_result.json',JSON.stringify(result,null,2));
console.log(JSON.stringify({metrics:result.metrics,comparisons:result.comparisons,proxy_gate:result.proxy_gate},null,2));
