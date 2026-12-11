'use strict';
const F = require('./fold.js');
// Largest upright square of one facet fully visible on side A, front or back view.
function findQR(m, N) {
  N = N || 400;
  const b = m.bounds(); const S = Math.max(b[2]-b[0], b[3]-b[1]);
  const res = [];
  for (const view of ['front','back']) {
    const grid = new Int32Array(N*N).fill(-1);
    for (let j=0;j<N;j++) for (let i=0;i<N;i++) {
      const x=[b[0]+(i+0.5)/N*S, b[1]+(j+0.5)/N*S];
      let best=-1, bz= view==='front'?-1e9:1e9;
      m.facets.forEach((f,k)=>{ if(F.inside(f.poly,x)){ if(view==='front'?f.z>bz:f.z<bz){bz=f.z;best=k;} } });
      if (best>=0) { const aUp=F.det(m.facets[best].M)>0; if ((view==='front')===aUp) grid[j*N+i]=best; }
    }
    // max square of equal id (DP)
    const dp=new Int32Array(N*N);
    let bestS=0,bi=0,bj=0;
    for (let j=0;j<N;j++) for (let i=0;i<N;i++){
      const id=grid[j*N+i]; if(id<0){dp[j*N+i]=0;continue;}
      if(i===0||j===0){dp[j*N+i]=1;}
      else { const a=grid[(j-1)*N+i]===id?dp[(j-1)*N+i]:0, c=grid[j*N+i-1]===id?dp[j*N+i-1]:0, d=grid[(j-1)*N+i-1]===id?dp[(j-1)*N+i-1]:0; dp[j*N+i]=1+Math.min(a,c,d); }
      if(dp[j*N+i]>bestS){bestS=dp[j*N+i];bi=i;bj=j;}
    }
    if (bestS>0) {
      const s=bestS/N*S, x1=b[0]+(bi+1)/N*S, y1=b[1]+(bj+1)/N*S;
      res.push({view, size:s, rect:[x1-s,y1-s,x1,y1], facet:grid[bj*N+bi]});
    }
  }
  return res.sort((a,b)=>b.size-a.size);
}
module.exports={findQR};
