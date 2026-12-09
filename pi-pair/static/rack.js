function G(t,n){return[t[1]*n[2]-t[2]*n[1],t[2]*n[0]-t[0]*n[2],t[0]*n[1]-t[1]*n[0]]}function k(t){let n=Math.hypot(t[0],t[1],t[2])||1;return[t[0]/n,t[1]/n,t[2]/n]}function H(t,n,o){let e=Math.cos(o),a=Math.sin(o),r=Math.cos(n),c=Math.sin(n),i=k([c*e,a,r*e]),d=k([r,0,-c]),s=k(G(i,d));return{origin:t,x:d,y:s,z:i}}function F(t,n){return[t.origin[0]+n[0]*t.x[0]+n[1]*t.y[0]+n[2]*t.z[0],t.origin[1]+n[0]*t.x[1]+n[1]*t.y[1]+n[2]*t.z[1],t.origin[2]+n[0]*t.x[2]+n[1]*t.y[2]+n[2]*t.z[2]]}var St={origin:[0,0,0],x:[1,0,0],y:[0,1,0],z:[0,0,1]},I=class{constructor(){this.pos=[];this.nrm=[];this.col=[];this.idx=[]}box(n,o,e,a,r,c,i){this.orientedBox(St,[(n+a)/2,(o+r)/2,(e+c)/2],[Math.abs(a-n),Math.abs(r-o),Math.abs(c-e)],i)}orientedBox(n,o,e,a){let r=e[0]/2,c=e[1]/2,i=e[2]/2,d=[{n:[0,0,1],corners:[[-r,-c,i],[r,-c,i],[r,c,i],[-r,c,i]]},{n:[0,0,-1],corners:[[r,-c,-i],[-r,-c,-i],[-r,c,-i],[r,c,-i]]},{n:[1,0,0],corners:[[r,-c,i],[r,-c,-i],[r,c,-i],[r,c,i]]},{n:[-1,0,0],corners:[[-r,-c,-i],[-r,-c,i],[-r,c,i],[-r,c,-i]]},{n:[0,1,0],corners:[[-r,c,i],[r,c,i],[r,c,-i],[-r,c,-i]]},{n:[0,-1,0],corners:[[-r,-c,-i],[r,-c,-i],[r,-c,i],[-r,-c,i]]}];for(let s of d){let u=k([s.n[0]*n.x[0]+s.n[1]*n.y[0]+s.n[2]*n.z[0],s.n[0]*n.x[1]+s.n[1]*n.y[1]+s.n[2]*n.z[1],s.n[0]*n.x[2]+s.n[1]*n.y[2]+s.n[2]*n.z[2]]),[h,m,b,y]=s.corners.map(f=>F(n,[o[0]+f[0],o[1]+f[1],o[2]+f[2]]));h&&m&&b&&y&&this.quad([h,m,b,y],u,a)}}quad(n,o,e){let a=this.pos.length/3;for(let r of n)this.pos.push(r[0],r[1],r[2]),this.nrm.push(o[0],o[1],o[2]),this.col.push(e[0],e[1],e[2],e[3]);this.idx.push(a,a+1,a+2,a,a+2,a+3)}tube(n,o,e,a,r,c,i){let d=[o[0]-n[0],o[1]-n[1],o[2]-n[2]];if(Math.hypot(d[0],d[1],d[2])<1e-6)return;let u=k(d),h=Math.abs(u[1])<.85?[0,1,0]:[1,0,0],m=k(G(h,u)),b=k(G(u,m)),y=x=>{let R=this.pos.length/3;for(let D=0;D<r;D+=1){let Q=D/r*Math.PI*2,z=Math.cos(Q),W=Math.sin(Q),P=k([m[0]*z+b[0]*W,m[1]*z+b[1]*W,m[2]*z+b[2]*W]);this.pos.push(x[0]+P[0]*e,x[1]+P[1]*e,x[2]+P[2]*e),this.nrm.push(P[0],P[1],P[2]),this.col.push(a[0],a[1],a[2],a[3])}return R},f=y(n),S=y(o);for(let x=0;x<r;x+=1){let R=(x+1)%r;this.idx.push(f+x,f+R,S+R,f+x,S+R,S+x)}c&&this.cap(n,m,b,[-u[0],-u[1],-u[2]],e,a,r),i&&this.cap(o,m,b,u,e,a,r)}polyline(n,o,e,a=8){for(let r=0;r<n.length-1;r+=1){let c=n[r],i=n[r+1];!c||!i||this.tube(c,i,o,e,a,r===0,r===n.length-2)}}pack(){let n=this.pos.length/3;if(n>65535)throw new Error("rack mesh is too large");let o=new Float32Array(n*10);for(let e=0;e<n;e+=1){let a=e*10;o.set(this.pos.slice(e*3,e*3+3),a),o.set(this.nrm.slice(e*3,e*3+3),a+3),o.set(this.col.slice(e*4,e*4+4),a+6)}return{data:o,indices:Uint16Array.from(this.idx)}}cap(n,o,e,a,r,c,i){let d=this.pos.length/3,s=u=>{this.pos.push(u[0],u[1],u[2]),this.nrm.push(a[0],a[1],a[2]),this.col.push(c[0],c[1],c[2],c[3])};s(n);for(let u=0;u<i;u+=1){let h=u/i*Math.PI*2,m=Math.cos(h),b=Math.sin(h);s([n[0]+(o[0]*m+e[0]*b)*r,n[1]+(o[1]*m+e[1]*b)*r,n[2]+(o[2]*m+e[2]*b)*r])}for(let u=0;u<i;u+=1)this.idx.push(d,d+1+u,d+1+(u+1)%i)}};var E=[.3,.35,.44,.05],U=[.19,.22,.28,.08],rt=[.055,.062,.08,0],at=[.02,.02,.025,0],ct=[.74,.76,.79,.7],B=[.04,.042,.048,.8],Tt=[.25,.95,.42,0],Pt=[.72,.1,.1,.3],Mt=[.86,.86,.86,.3],L=[.14,.155,.19,.02],Ft=[.05,.28,.16,.35],l={w:.094,d:.13,h:.197},v={w:.057,d:.085,h:.183},it=.003,p=3e-4,j={tower:[0,0,l.w,l.d],wing:[-v.w,0,0,v.d]},w=[.018,.092,.06],Lt={origin:[-v.w,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},Vt={origin:[-v.w,0,v.d],u:[1,0,0],v:[0,1,0],normal:[0,0,1]},_t={origin:[0,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},tt={origin:[l.w,0,0],u:[0,0,1],v:[0,1,0],normal:[1,0,0]},nt={origin:[-v.w,0,0],u:[1,0,0],v:[0,1,0],normal:[0,0,-1]},It={origin:[0,l.h,0],u:[1,0,0],v:[0,0,1],normal:[0,1,0]},Bt={origin:[-v.w,v.h,0],u:[1,0,0],v:[0,0,1],normal:[0,1,0]},M=.016,O=.008,ot=.004,st=[[.65,.85],[.34,.52],[.05,.24]],q=[{top:.06,bottom:.39,inset:.11,portRow:.7,covered:!1},{top:.4,bottom:.69,inset:.14,portRow:.7,covered:!1},{top:.7,bottom:.965,inset:.17,portRow:.8,covered:!0}],et={yaw:.12,pitch:-.04,led:!1,antenna:{yaw:.35,pitch:.5,length:.095}},Ot=[{yaw:.1,pitch:0,led:!0},et,et];function g(t,n,o,e,a,r){let c=(i,d)=>[n.origin[0]+n.u[0]*i+n.v[0]*d+n.normal[0]*p,n.origin[1]+n.u[1]*i+n.v[1]*d+n.normal[1]*p,n.origin[2]+n.u[2]*i+n.v[2]*d+n.normal[2]*p];t.quad([c(o,a),c(e,a),c(e,r),c(o,r)],n.normal,rt)}function Y(t,n,o,e,a){g(t,n,a,o-a,a,a+.0016),g(t,n,a,o-a,e-a-.0016,e-a),g(t,n,a,a+.0016,a,e-a),g(t,n,o-a-.0016,o-a,a,e-a)}function ut(t,n,o,e,a,r,c){t.quad([[n,o,r],[e,o,r],[e,a,r],[n,a,r]],[0,0,1],c)}function Nt(t){for(let n of[.018,.047])for(let o=0;o<30;o+=1){let e=.014+o*.0053;g(t,Lt,n-.0042,n+.0042,e,e+.0022)}for(let[n,o]of st){let e=(o-n)*l.h/7;for(let a=0;a<7;a+=1){let r=n*l.h+a*e;g(t,Vt,.008,v.w-.004,r,r+e*.5),g(t,_t,v.d+.004,l.d-.012,r,r+e*.5)}}}function dt(t){return{low:l.h*(1-t.bottom)+.003,high:l.h*(1-t.top)-.003}}function Ct(t,n,o){let e=O,a=l.w-O,r=M;t.quad([[e,n,r-p],[a,n,r-p],[a,o,r-p],[e,o,r-p]],[0,0,-1],L),t.quad([[e,n+p,0],[a,n+p,0],[a,n+p,r],[e,n+p,r]],[0,1,0],L),t.quad([[e,o-p,0],[a,o-p,0],[a,o-p,r],[e,o-p,r]],[0,-1,0],L),t.quad([[e+p,n,0],[e+p,o,0],[e+p,o,r],[e+p,n,r]],[1,0,0],L),t.quad([[a-p,n,0],[a-p,o,0],[a-p,o,r],[a-p,n,r]],[-1,0,0],L);for(let i=0;i<6;i+=1){let d=e+.006+i*.0118,s=n+2*p;t.quad([[d,s,.003],[d+.0045,s,.003],[d+.0045,s,r-.003],[d,s,r-.003]],[0,1,0],at)}let c=n+.006;t.box(.015,c,.003,.071,c+.0016,r,Ft),t.box(.02,c+.0016,.004,.066,c+.0116,.0075,B)}function Dt(t){let n=O,o=l.w-O;t.box(0,0,0,n,l.h,M,E),t.box(o,0,0,l.w,l.h,M,E);let e=0;for(let a of[...q].reverse()){let{low:r,high:c}=dt(a);t.box(n,e,0,o,r,M,E),Ct(t,r,c),e=c}t.box(n,e,0,o,l.h,M,E)}function zt(t){for(let[n,o]of st){let e=(o-n)*l.h/7;for(let a=0;a<7;a+=1){let r=n*l.h+a*e;g(t,tt,.02,.078,r,r+e*.5)}}g(t,tt,.098,.116,.006,l.h-.006);for(let n of q){let{low:o,high:e}=dt(n),a=(o+e)/2;t.box(l.w,a-.0025,.096,l.w+.002,a+.0025,.118,E)}}function Wt(t){Y(t,nt,v.w,v.h,.006);for(let n of[.019,.038])for(let o=0;o<14;o+=1){let e=.02+o*.0105;g(t,nt,n-.006,n+.006,e,e+.0035)}}function Gt(t){t.box(0,0,-.0012,l.w+.0012,ot,l.d+.0012,U),t.box(-v.w-.0012,0,-.0012,0,ot,v.d+.0012,U)}function X(t,n,o,e,a,r){let c=l.d+it;t.box(n-e/2,o-a/2,c,n+e/2,o+a/2,c+.002,ct);let i=.0016,d=(a-i*(r+1))/r;for(let s=0;s<r;s+=1){let u=o+a/2-i-s*(d+i);ut(t,n-e/2+i,u-d,n+e/2-i,u,c+.002+p,at)}}function Ht(t,n,o){let e=H(n,o.yaw,o.pitch),a=.012,r=.034;if(t.orientedBox(e,[0,0,a/2],[.012,.0045,a],ct),t.orientedBox(e,[0,0,a+r/2],[.018,.008,r],B),o.led&&t.orientedBox(e,[-.0055,.0042,a+.007],[.0022,6e-4,.0022],Tt),!o.antenna)return;let c=F(e,[0,0,a+r]),i=F(e,[0,0,a+r+.006]);t.tube(c,i,.0042,B,10,!1,!1);let d=H(i,o.antenna.yaw,o.antenna.pitch);t.tube(i,F(d,[0,0,o.antenna.length]),.0036,B,10,!0,!0)}function Xt(t){let n=l.d,o=n+it;q.forEach((e,a)=>{let r=l.w*e.inset,c=l.w*.97,i=l.h*(1-e.top),d=l.h*(1-e.bottom),s=c-r,u=i-d;ut(t,r-.0016,d-.0016,c+.0016,i+.0016,n+p,rt),t.box(r,d,n,c,i,o,E);let h=i-u*e.portRow,m=R=>r+s*R;X(t,m(.245),h,.016,.0135,1),X(t,m(.573),h,.0135,.0155,2),X(t,m(.844),h,.0135,.0155,2);let b=Ot[a];if(b){let R=e.covered?-.0039:.0039;Ht(t,[m(.844),h+R,o+.002],b)}e.covered&&t.box(r-.002,i-u*.58,o,c+.002,i+.001,o+.006,U);let y=i-u*.19-.0022,f=r+s*.2,S=r+s*.96,x=e.covered?.011:.008;t.box(f,y,o+x-.0045,S,y+.0045,o+x,E),t.box(f,y,o,f+.004,y+.0045,o+x,E),t.box(S-.004,y,o,S,y+.0045,o+x,E)})}function Ut(t){let n=o=>[[-.05+o,.06,.003],[-.05+o,.058,-.012],[-.052+o,.03,-.02],[-.05+o,.0016,-.03],[-.06+o,.0016,-.07]];t.polyline(n(0),.0015,Pt,6),t.polyline(n(.0042),.0015,Mt,6)}function lt(){let t=new I;return t.box(0,0,M,l.w,l.h,l.d,E),t.box(-v.w,0,0,0,v.h,v.d,E),Dt(t),Nt(t),zt(t),Wt(t),Y(t,It,l.w,l.d,.005),Y(t,Bt,v.w,v.d,.005),Gt(t),Xt(t),Ut(t),t.pack()}var V={yaw:-.94,pitch:.22,dist:.5},Yt=.02,jt=.28,qt=1.5,Kt=.2,Zt=1.2,pt=.007,$t=14,ft={angle:1e-4,dist:1e-5};function Jt(t,n,o,e){let a=1/t,r=1/(o-e),c=new Float32Array(16);return c[0]=a/n,c[5]=a,c[10]=(e+o)*r,c[11]=-1,c[14]=2*e*o*r,c}function Qt(t,n){let o=t[0]-n[0],e=t[1]-n[1],a=t[2]-n[2],r=Math.hypot(o,e,a)||1,c=o/r,i=e/r,d=a/r,s=Math.hypot(d,c)||1,u=d/s,h=-c/s,m=i*h,b=d*u-c*h,y=-i*u,f=new Float32Array(16);return f[0]=u,f[1]=m,f[2]=c,f[5]=b,f[6]=i,f[8]=h,f[9]=y,f[10]=d,f[12]=-(u*t[0]+h*t[2]),f[13]=-(m*t[0]+b*t[1]+y*t[2]),f[14]=-(c*t[0]+i*t[1]+d*t[2]),f[15]=1,f}function tn(t,n){let o=new Float32Array(16);for(let e=0;e<4;e+=1)for(let a=0;a<4;a+=1)o[e*4+a]=(t[a]??0)*(n[e*4]??0)+(t[4+a]??0)*(n[e*4+1]??0)+(t[8+a]??0)*(n[e*4+2]??0)+(t[12+a]??0)*(n[e*4+3]??0);return o}var N=class{constructor(){this.target={...V};this.shown={...V};this.spinning=!0}get distance(){return this.target.dist}rotate(n,o){this.spinning=!1,this.target.yaw-=n*pt,this.target.pitch=Math.min(qt,Math.max(Yt,this.target.pitch-o*pt))}setDistance(n){this.spinning=!1,this.target.dist=Math.min(Zt,Math.max(Kt,n))}zoomBy(n){this.setDistance(this.target.dist*n)}reset(){this.spinning=!1,Object.assign(this.target,V),this.target.yaw=V.yaw+Math.round((this.shown.yaw-V.yaw)/(2*Math.PI))*2*Math.PI}step(n,o){this.spinning&&!o&&(this.target.yaw+=jt*n);let e=o?1:1-Math.exp(-n*$t),a=this.spinning&&!o;for(let r of["yaw","pitch","dist"]){let c=this.target[r]-this.shown[r],i=r==="dist"?ft.dist:ft.angle;if(Math.abs(c)<i){this.shown[r]=this.target[r];continue}this.shown[r]+=c*e,a=!0}return a}frame(n){let{yaw:o,pitch:e,dist:a}=this.shown,r=Math.cos(e),c=[w[0]+a*r*Math.sin(o),w[1]+a*Math.sin(e),w[2]+a*r*Math.cos(o)],i=.38*Math.max(1,.8/n);return{viewProj:tn(Jt(i,n,.05,20),Qt(c,w)),eye:c}}};var C=[.039,.039,.039],on=1.5,K=4,ht=`
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
`,en=`
attribute vec3 aPos;
attribute vec3 aNrm;
attribute vec4 aSurf;
uniform mat4 uViewProj;
varying vec3 vPos;
varying vec3 vNrm;
varying vec4 vSurf;
void main() {
  vPos = aPos;
  vNrm = aNrm;
  vSurf = aSurf;
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
`,rn=`${ht}
uniform vec3 uEye;
varying vec3 vPos;
varying vec3 vNrm;
varying vec4 vSurf;
void main() {
  vec3 n = normalize(vNrm);
  vec3 v = normalize(uEye - vPos);
  vec3 key = normalize(vec3(-0.45, 0.85, 0.55));
  vec3 fill = normalize(vec3(0.7, 0.25, 0.6));
  vec3 back = normalize(vec3(-0.35, 0.45, -0.85));
  vec3 light = mix(vec3(0.13, 0.13, 0.15), vec3(0.42, 0.46, 0.56), n.y * 0.5 + 0.5);
  light += vec3(1.0, 0.96, 0.9) * 0.62 * max(dot(n, key), 0.0);
  light += vec3(0.5, 0.6, 0.9) * 0.16 * max(dot(n, fill), 0.0);
  light += vec3(0.6, 0.66, 0.9) * 0.3 * max(dot(n, back), 0.0);
  light += vec3(0.85, 0.9, 1.0) * 0.22 * max(dot(n, v), 0.0);
  float grounded = mix(0.62, 1.0, smoothstep(0.0, 0.07, vPos.y));
  float gloss = vSurf.a;
  float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0);
  vec3 color = vSurf.rgb * light * grounded;
  color += gloss * 0.55 * pow(max(dot(n, normalize(key + v)), 0.0), 40.0);
  color += rim * (0.05 + 0.1 * gloss) * vec3(0.55, 0.65, 1.0);
  gl_FragColor = vec4(color, 1.0);
}
`,an=`
attribute vec2 aXZ;
uniform mat4 uViewProj;
varying vec2 vXZ;
void main() {
  vXZ = aXZ;
  gl_Position = uViewProj * vec4(aXZ.x, 0.0, aXZ.y, 1.0);
}
`,cn=`${ht}
uniform vec4 uTower;
uniform vec4 uWing;
uniform vec2 uCenter;
uniform vec3 uBackground;
varying vec2 vXZ;
float footprint(vec2 p, vec4 b) {
  vec2 extent = (b.zw - b.xy) * 0.5;
  vec2 d = abs(p - (b.xy + b.zw) * 0.5) - extent;
  return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}
float distanceToRack(vec2 p) {
  return min(footprint(p, uTower), footprint(p, uWing));
}
void main() {
  vec3 floorColor = mix(vec3(0.115, 0.12, 0.14), uBackground, smoothstep(0.12, 0.7, length(vXZ - uCenter)));
  float contact = exp(-max(distanceToRack(vXZ), 0.0) / 0.008);
  float occlusion = exp(-max(distanceToRack(vXZ - vec2(0.03, -0.035)), 0.0) / 0.035);
  float shade = clamp(1.0 - 0.55 * occlusion - 0.35 * contact, 0.0, 1.0);
  gl_FragColor = vec4(floorColor * shade, 1.0);
}
`;function mt(t,n,o){let e=t.createShader(n);if(!e)throw new Error("shader");if(t.shaderSource(e,o),t.compileShader(e),!t.getShaderParameter(e,t.COMPILE_STATUS))throw t.deleteShader(e),new Error("shader");return e}function bt(t,n,o,e){let a=t.createProgram();if(!a)throw new Error("program");t.attachShader(a,mt(t,t.VERTEX_SHADER,n)),t.attachShader(a,mt(t,t.FRAGMENT_SHADER,o));for(let[r,c]of e.entries())t.bindAttribLocation(a,r,c);if(t.linkProgram(a),!t.getProgramParameter(a,t.LINK_STATUS))throw t.deleteProgram(a),new Error("program");return a}function Z(t,n,o){let e=t.createBuffer();return t.bindBuffer(n,e),t.bufferData(n,o,t.STATIC_DRAW),e}function vt(t){let n=bt(t,en,rn,["aPos","aNrm","aSurf"]),o=bt(t,an,cn,["aXZ"]),e=lt(),a=Z(t,t.ARRAY_BUFFER,e.data),r=Z(t,t.ELEMENT_ARRAY_BUFFER,e.indices),c=on,i=Z(t,t.ARRAY_BUFFER,new Float32Array([-c,-c,c,-c,-c,c,c,c])),d=t.getUniformLocation(n,"uViewProj"),s=t.getUniformLocation(n,"uEye"),u=t.getUniformLocation(o,"uViewProj");return t.useProgram(o),t.uniform4fv(t.getUniformLocation(o,"uTower"),j.tower),t.uniform4fv(t.getUniformLocation(o,"uWing"),j.wing),t.uniform2f(t.getUniformLocation(o,"uCenter"),w[0],w[2]),t.uniform3fv(t.getUniformLocation(o,"uBackground"),C),t.enable(t.DEPTH_TEST),t.clearColor(C[0],C[1],C[2],1),t.enableVertexAttribArray(0),{draw(h,m){t.clear(t.COLOR_BUFFER_BIT|t.DEPTH_BUFFER_BIT),t.useProgram(o),t.uniformMatrix4fv(u,!1,h),t.bindBuffer(t.ARRAY_BUFFER,i),t.vertexAttribPointer(0,2,t.FLOAT,!1,0,0),t.drawArrays(t.TRIANGLE_STRIP,0,4),t.enableVertexAttribArray(1),t.enableVertexAttribArray(2),t.useProgram(n),t.uniformMatrix4fv(d,!1,h),t.uniform3fv(s,m),t.bindBuffer(t.ARRAY_BUFFER,a);let b=10*K;t.vertexAttribPointer(0,3,t.FLOAT,!1,b,0),t.vertexAttribPointer(1,3,t.FLOAT,!1,b,3*K),t.vertexAttribPointer(2,4,t.FLOAT,!1,b,6*K),t.bindBuffer(t.ELEMENT_ARRAY_BUFFER,r),t.drawElements(t.TRIANGLES,e.indices.length,t.UNSIGNED_SHORT,0),t.disableVertexAttribArray(1),t.disableVertexAttribArray(2)}}}var yt=`.rack-view {
  position: fixed;
  inset: 0;
  z-index: 80;
  background: #0a0a0a;
  color: #f4f4f5;
  touch-action: none;
}

.rack-view[hidden] { display: none !important; }
.rack-fallback[hidden] { display: none !important; }

.rack-view canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
  touch-action: none;
}

.rack-view canvas { cursor: grab; }
.rack-view canvas:active { cursor: grabbing; }

.rack-bar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: calc(12px + env(safe-area-inset-top)) 16px 28px;
  background: linear-gradient(to bottom, rgba(10, 10, 10, 0.92), rgba(10, 10, 10, 0));
  pointer-events: none;
}

.rack-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.rack-actions {
  display: flex;
  gap: 8px;
  pointer-events: auto;
}

.rack-btn {
  height: 36px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.10);
  background: #101010;
  color: #f4f4f5;
  font-size: 13px;
  font-weight: 500;
}

.rack-btn:hover { background: #18181b; }

.rack-btn:focus-visible {
  outline: 1px solid rgba(255, 255, 255, 0.28);
  outline-offset: 2px;
}

.rack-close {
  width: 36px;
  padding: 0;
  font-size: 20px;
  line-height: 1;
}

.rack-hint {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 2;
  margin: 0;
  padding: 18px 16px calc(14px + env(safe-area-inset-bottom));
  text-align: center;
  font-size: 12px;
  color: #a1a1aa;
  background: linear-gradient(to top, rgba(10, 10, 10, 0.88), rgba(10, 10, 10, 0));
  pointer-events: none;
}

.rack-fallback {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: grid;
  place-items: center;
  margin: 0;
  padding: 24px;
  text-align: center;
  background: #0a0a0a;
  color: #f4f4f5;
}

@media (prefers-reduced-motion: reduce) {
  .rack-view,
  .rack-view * {
    animation: none !important;
    transition: none !important;
  }
}
`;var un=.0011,dn=.05,ln=2,_=null,$=null;function A(t,n,o){let e=document.createElement(t);return n&&(e.className=n),o!=null&&(e.textContent=o),e}function pn(){if(document.getElementById("rackStyle"))return;let t=document.createElement("style");t.id="rackStyle",t.textContent=yt,document.head.appendChild(t)}function xt(t){let n=t.canvas.getContext("webgl",{alpha:!1,antialias:!0,depth:!0,stencil:!1,powerPreference:"low-power"});try{t.scene=n?vt(n):null}catch{t.scene=null}t.fallback.hidden=t.scene!==null}function fn(t){let n=t.canvas.getContext("webgl"),o=t.scene;if(!n||!o||n.isContextLost())return;let e=t.canvas.clientWidth,a=t.canvas.clientHeight;if(e<2||a<2)return;let r=Math.min(window.devicePixelRatio||1,ln),c=Math.floor(e*r),i=Math.floor(a*r);(t.canvas.width!==c||t.canvas.height!==i)&&(t.canvas.width=c,t.canvas.height=i),n.viewport(0,0,c,i);let{viewProj:d,eye:s}=t.orbit.frame(e/a);o.draw(d,s)}function gt(t,n){if(t.raf=0,!t.open||document.hidden)return;let o=Math.min((n-t.lastFrame)/1e3,dn);t.lastFrame=n;let e=window.matchMedia("(prefers-reduced-motion: reduce)").matches,a=t.orbit.step(o,e);fn(t),a&&(t.raf=requestAnimationFrame(r=>gt(t,r)))}function T(t){t.raf||!t.open||document.hidden||(t.lastFrame=performance.now(),t.raf=requestAnimationFrame(n=>gt(t,n)))}function Rt(t){let[n,o]=[...t.values()];return!n||!o?null:Math.hypot(n.x-o.x,n.y-o.y)}function mn(t,n){t.canvas.setPointerCapture(n.pointerId),t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let o=Rt(t.pointers);o&&(t.pinch={span:o,dist:t.orbit.distance})}function bn(t,n){let o=t.pointers.get(n.pointerId);if(!o)return;t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let e=Rt(t.pointers);t.pinch&&e?t.orbit.setDistance(t.pinch.dist*(t.pinch.span/e)):t.orbit.rotate(n.clientX-o.x,n.clientY-o.y),T(t)}function Et(t,n){t.pointers.delete(n.pointerId),t.pointers.size<2&&(t.pinch=null),t.canvas.hasPointerCapture(n.pointerId)&&t.canvas.releasePointerCapture(n.pointerId)}function hn(t,n){n.preventDefault();let o=n.deltaMode===1?16:n.deltaMode===2?window.innerHeight:1;t.orbit.zoomBy(Math.exp(n.deltaY*o*un)),T(t)}function At(t){t.key!=="Escape"||!_?.open||(t.preventDefault(),t.stopPropagation(),J())}function kt(t){let n=document.querySelector(".app");n instanceof HTMLElement&&(n.inert=t)}function wt(t){let n=document.getElementById("rackLink");n&&n.setAttribute("aria-expanded",t?"true":"false")}function vn(){pn();let t=A("div","rack-view");t.id="rackView",t.hidden=!0,t.setAttribute("role","dialog"),t.setAttribute("aria-modal","true"),t.setAttribute("aria-label","Raspberry Pi rack");let n=A("canvas");n.width=2,n.height=2;let o=A("p","rack-fallback","WebGL is unavailable in this browser, so the rack cannot be shown.");o.hidden=!0;let e=A("div","rack-bar"),a=A("p","rack-title","Raspberry Pi rack"),r=A("div","rack-actions"),c=A("button","rack-btn","Reset view");c.type="button";let i=A("button","rack-btn rack-close","\xD7");i.type="button",i.setAttribute("aria-label","Close rack"),r.append(c,i),e.append(a,r);let d=A("p","rack-hint","Drag to orbit \xB7 scroll or pinch to zoom");t.append(n,o,e,d),document.body.append(t);let s={root:t,canvas:n,fallback:o,closeBtn:i,scene:null,orbit:new N,open:!1,raf:0,lastFrame:0,pointers:new Map,pinch:null};return n.addEventListener("pointerdown",u=>mn(s,u)),n.addEventListener("pointermove",u=>bn(s,u)),n.addEventListener("pointerup",u=>Et(s,u)),n.addEventListener("pointercancel",u=>Et(s,u)),n.addEventListener("wheel",u=>hn(s,u),{passive:!1}),n.addEventListener("webglcontextlost",u=>{u.preventDefault(),s.scene=null,s.fallback.hidden=!1}),n.addEventListener("webglcontextrestored",()=>{xt(s),T(s)}),c.addEventListener("click",()=>{s.orbit.reset(),T(s)}),i.addEventListener("click",()=>J()),new ResizeObserver(()=>T(s)).observe(t),document.addEventListener("visibilitychange",()=>T(s)),xt(s),s}function yn(){let t=_??vn();_=t,!t.open&&($=document.activeElement instanceof HTMLElement?document.activeElement:null,t.open=!0,t.root.hidden=!1,kt(!0),wt(!0),document.addEventListener("keydown",At,!0),t.closeBtn.focus(),T(t))}function J(){let t=_;if(!t?.open)return;t.open=!1,t.raf&&cancelAnimationFrame(t.raf),t.raf=0,t.pointers.clear(),t.pinch=null,t.root.hidden=!0,document.removeEventListener("keydown",At,!0),kt(!1),wt(!1);let n=$??document.getElementById("rackLink");$=null,n instanceof HTMLElement&&n.focus()}function Ln(){_?.open?J():yn()}export{Ln as toggleRack};
