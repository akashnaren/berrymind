function H(t,n){return[t[1]*n[2]-t[2]*n[1],t[2]*n[0]-t[0]*n[2],t[0]*n[1]-t[1]*n[0]]}function A(t){let n=Math.hypot(t[0],t[1],t[2])||1;return[t[0]/n,t[1]/n,t[2]/n]}function W(t,n,e){let o=Math.cos(e),a=Math.sin(e),r=Math.cos(n),c=Math.sin(n),i=A([c*o,a,r*o]),d=A([r,0,-c]),s=A(H(i,d));return{origin:t,x:d,y:s,z:i}}function F(t,n){return[t.origin[0]+n[0]*t.x[0]+n[1]*t.y[0]+n[2]*t.z[0],t.origin[1]+n[0]*t.x[1]+n[1]*t.y[1]+n[2]*t.z[1],t.origin[2]+n[0]*t.x[2]+n[1]*t.y[2]+n[2]*t.z[2]]}var kt={origin:[0,0,0],x:[1,0,0],y:[0,1,0],z:[0,0,1]},I=class{constructor(){this.pos=[];this.nrm=[];this.col=[];this.idx=[]}box(n,e,o,a,r,c,i){this.orientedBox(kt,[(n+a)/2,(e+r)/2,(o+c)/2],[Math.abs(a-n),Math.abs(r-e),Math.abs(c-o)],i)}orientedBox(n,e,o,a){let r=o[0]/2,c=o[1]/2,i=o[2]/2,d=[{n:[0,0,1],corners:[[-r,-c,i],[r,-c,i],[r,c,i],[-r,c,i]]},{n:[0,0,-1],corners:[[r,-c,-i],[-r,-c,-i],[-r,c,-i],[r,c,-i]]},{n:[1,0,0],corners:[[r,-c,i],[r,-c,-i],[r,c,-i],[r,c,i]]},{n:[-1,0,0],corners:[[-r,-c,-i],[-r,-c,i],[-r,c,i],[-r,c,-i]]},{n:[0,1,0],corners:[[-r,c,i],[r,c,i],[r,c,-i],[-r,c,-i]]},{n:[0,-1,0],corners:[[-r,-c,-i],[r,-c,-i],[r,-c,i],[-r,-c,i]]}];for(let s of d){let u=A([s.n[0]*n.x[0]+s.n[1]*n.y[0]+s.n[2]*n.z[0],s.n[0]*n.x[1]+s.n[1]*n.y[1]+s.n[2]*n.z[1],s.n[0]*n.x[2]+s.n[1]*n.y[2]+s.n[2]*n.z[2]]),[v,b,h,y]=s.corners.map(f=>F(n,[e[0]+f[0],e[1]+f[1],e[2]+f[2]]));v&&b&&h&&y&&this.quad([v,b,h,y],u,a)}}quad(n,e,o){let a=this.pos.length/3;for(let r of n)this.pos.push(r[0],r[1],r[2]),this.nrm.push(e[0],e[1],e[2]),this.col.push(o[0],o[1],o[2],o[3]);this.idx.push(a,a+1,a+2,a,a+2,a+3)}tube(n,e,o,a,r,c,i){let d=[e[0]-n[0],e[1]-n[1],e[2]-n[2]];if(Math.hypot(d[0],d[1],d[2])<1e-6)return;let u=A(d),v=Math.abs(u[1])<.85?[0,1,0]:[1,0,0],b=A(H(v,u)),h=A(H(u,b)),y=x=>{let R=this.pos.length/3;for(let z=0;z<r;z+=1){let Q=z/r*Math.PI*2,D=Math.cos(Q),G=Math.sin(Q),P=A([b[0]*D+h[0]*G,b[1]*D+h[1]*G,b[2]*D+h[2]*G]);this.pos.push(x[0]+P[0]*o,x[1]+P[1]*o,x[2]+P[2]*o),this.nrm.push(P[0],P[1],P[2]),this.col.push(a[0],a[1],a[2],a[3])}return R},f=y(n),S=y(e);for(let x=0;x<r;x+=1){let R=(x+1)%r;this.idx.push(f+x,f+R,S+R,f+x,S+R,S+x)}c&&this.cap(n,b,h,[-u[0],-u[1],-u[2]],o,a,r),i&&this.cap(e,b,h,u,o,a,r)}polyline(n,e,o,a=8){for(let r=0;r<n.length-1;r+=1){let c=n[r],i=n[r+1];!c||!i||this.tube(c,i,e,o,a,r===0,r===n.length-2)}}pack(){let n=this.pos.length/3;if(n>65535)throw new Error("rack mesh is too large");let e=new Float32Array(n*10);for(let o=0;o<n;o+=1){let a=o*10;e.set(this.pos.slice(o*3,o*3+3),a),e.set(this.nrm.slice(o*3,o*3+3),a+3),e.set(this.col.slice(o*4,o*4+4),a+6)}return{data:e,indices:Uint16Array.from(this.idx)}}cap(n,e,o,a,r,c,i){let d=this.pos.length/3,s=u=>{this.pos.push(u[0],u[1],u[2]),this.nrm.push(a[0],a[1],a[2]),this.col.push(c[0],c[1],c[2],c[3])};s(n);for(let u=0;u<i;u+=1){let v=u/i*Math.PI*2,b=Math.cos(v),h=Math.sin(v);s([n[0]+(e[0]*b+o[0]*h)*r,n[1]+(e[1]*b+o[1]*h)*r,n[2]+(e[2]*b+o[2]*h)*r])}for(let u=0;u<i;u+=1)this.idx.push(d,d+1+u,d+1+(u+1)%i)}};var E=[.3,.35,.44,.05],U=[.19,.22,.28,.08],ot=[.055,.062,.08,0],rt=[.02,.02,.025,0],at=[.74,.76,.79,.7],B=[.04,.042,.048,.8],St=[.25,.95,.42,0],Tt=[.72,.1,.1,.3],Pt=[.86,.86,.86,.3],L=[.14,.155,.19,.02],Mt=[.05,.28,.16,.35],l={w:.094,d:.13,h:.197},m={w:.057,d:.085,h:.183},ct=.003,p=3e-4,j={tower:[0,0,l.w,l.d],wing:[-m.w,0,0,m.d]},k=[.018,.092,.06],Ft={origin:[-m.w,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},Lt={origin:[-m.w,0,m.d],u:[1,0,0],v:[0,1,0],normal:[0,0,1]},Vt={origin:[0,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},tt={origin:[l.w,0,0],u:[0,0,1],v:[0,1,0],normal:[1,0,0]},nt={origin:[-m.w,0,0],u:[1,0,0],v:[0,1,0],normal:[0,0,-1]},_t={origin:[0,l.h,0],u:[1,0,0],v:[0,0,1],normal:[0,1,0]},It={origin:[-m.w,m.h,0],u:[1,0,0],v:[0,0,1],normal:[0,1,0]},M=.016,O=.008,et=.004,it=[[.65,.85],[.34,.52],[.05,.24]],q=[{top:.06,bottom:.39,inset:.11,portRow:.7,covered:!1},{top:.4,bottom:.69,inset:.14,portRow:.7,covered:!1},{top:.7,bottom:.965,inset:.17,portRow:.8,covered:!0}],Bt=[{yaw:.1,pitch:0,led:!0},{yaw:.12,pitch:-.04,led:!1,antenna:{yaw:.35,pitch:.5,length:.095}},{yaw:.15,pitch:-.26,led:!1,antenna:{yaw:.28,pitch:-.08,length:.1}}];function g(t,n,e,o,a,r){let c=(i,d)=>[n.origin[0]+n.u[0]*i+n.v[0]*d+n.normal[0]*p,n.origin[1]+n.u[1]*i+n.v[1]*d+n.normal[1]*p,n.origin[2]+n.u[2]*i+n.v[2]*d+n.normal[2]*p];t.quad([c(e,a),c(o,a),c(o,r),c(e,r)],n.normal,ot)}function Y(t,n,e,o,a){g(t,n,a,e-a,a,a+.0016),g(t,n,a,e-a,o-a-.0016,o-a),g(t,n,a,a+.0016,a,o-a),g(t,n,e-a-.0016,e-a,a,o-a)}function st(t,n,e,o,a,r,c){t.quad([[n,e,r],[o,e,r],[o,a,r],[n,a,r]],[0,0,1],c)}function Ot(t){for(let n of[.018,.047])for(let e=0;e<30;e+=1){let o=.014+e*.0053;g(t,Ft,n-.0042,n+.0042,o,o+.0022)}for(let[n,e]of it){let o=(e-n)*l.h/7;for(let a=0;a<7;a+=1){let r=n*l.h+a*o;g(t,Lt,.008,m.w-.004,r,r+o*.5),g(t,Vt,m.d+.004,l.d-.012,r,r+o*.5)}}}function ut(t){return{low:l.h*(1-t.bottom)+.003,high:l.h*(1-t.top)-.003}}function Nt(t,n,e){let o=O,a=l.w-O,r=M;t.quad([[o,n,r-p],[a,n,r-p],[a,e,r-p],[o,e,r-p]],[0,0,-1],L),t.quad([[o,n+p,0],[a,n+p,0],[a,n+p,r],[o,n+p,r]],[0,1,0],L),t.quad([[o,e-p,0],[a,e-p,0],[a,e-p,r],[o,e-p,r]],[0,-1,0],L),t.quad([[o+p,n,0],[o+p,e,0],[o+p,e,r],[o+p,n,r]],[1,0,0],L),t.quad([[a-p,n,0],[a-p,e,0],[a-p,e,r],[a-p,n,r]],[-1,0,0],L);for(let i=0;i<6;i+=1){let d=o+.006+i*.0118,s=n+2*p;t.quad([[d,s,.003],[d+.0045,s,.003],[d+.0045,s,r-.003],[d,s,r-.003]],[0,1,0],rt)}let c=n+.006;t.box(.015,c,.003,.071,c+.0016,r,Mt),t.box(.02,c+.0016,.004,.066,c+.0116,.0075,B)}function Ct(t){let n=O,e=l.w-O;t.box(0,0,0,n,l.h,M,E),t.box(e,0,0,l.w,l.h,M,E);let o=0;for(let a of[...q].reverse()){let{low:r,high:c}=ut(a);t.box(n,o,0,e,r,M,E),Nt(t,r,c),o=c}t.box(n,o,0,e,l.h,M,E)}function zt(t){for(let[n,e]of it){let o=(e-n)*l.h/7;for(let a=0;a<7;a+=1){let r=n*l.h+a*o;g(t,tt,.02,.078,r,r+o*.5)}}g(t,tt,.098,.116,.006,l.h-.006);for(let n of q){let{low:e,high:o}=ut(n),a=(e+o)/2;t.box(l.w,a-.0025,.096,l.w+.002,a+.0025,.118,E)}}function Dt(t){Y(t,nt,m.w,m.h,.006);for(let n of[.019,.038])for(let e=0;e<14;e+=1){let o=.02+e*.0105;g(t,nt,n-.006,n+.006,o,o+.0035)}}function Gt(t){t.box(0,0,-.0012,l.w+.0012,et,l.d+.0012,U),t.box(-m.w-.0012,0,-.0012,0,et,m.d+.0012,U)}function X(t,n,e,o,a,r){let c=l.d+ct;t.box(n-o/2,e-a/2,c,n+o/2,e+a/2,c+.002,at);let i=.0016,d=(a-i*(r+1))/r;for(let s=0;s<r;s+=1){let u=e+a/2-i-s*(d+i);st(t,n-o/2+i,u-d,n+o/2-i,u,c+.002+p,rt)}}function Ht(t,n,e){let o=W(n,e.yaw,e.pitch),a=.012,r=.034;if(t.orientedBox(o,[0,0,a/2],[.012,.0045,a],at),t.orientedBox(o,[0,0,a+r/2],[.018,.008,r],B),e.led&&t.orientedBox(o,[-.0055,.0042,a+.007],[.0022,6e-4,.0022],St),!e.antenna)return;let c=F(o,[0,0,a+r]),i=F(o,[0,0,a+r+.006]);t.tube(c,i,.0042,B,10,!1,!1);let d=W(i,e.antenna.yaw,e.antenna.pitch);t.tube(i,F(d,[0,0,e.antenna.length]),.0036,B,10,!0,!0)}function Wt(t){let n=l.d,e=n+ct;q.forEach((o,a)=>{let r=l.w*o.inset,c=l.w*.97,i=l.h*(1-o.top),d=l.h*(1-o.bottom),s=c-r,u=i-d;st(t,r-.0016,d-.0016,c+.0016,i+.0016,n+p,ot),t.box(r,d,n,c,i,e,E);let v=i-u*o.portRow,b=R=>r+s*R;X(t,b(.245),v,.016,.0135,1),X(t,b(.573),v,.0135,.0155,2),X(t,b(.844),v,.0135,.0155,2);let h=Bt[a];if(h){let R=o.covered?-.0039:.0039;Ht(t,[b(.844),v+R,e+.002],h)}o.covered&&t.box(r-.002,i-u*.58,e,c+.002,i+.001,e+.006,U);let y=i-u*.19-.0022,f=r+s*.2,S=r+s*.96,x=o.covered?.011:.008;t.box(f,y,e+x-.0045,S,y+.0045,e+x,E),t.box(f,y,e,f+.004,y+.0045,e+x,E),t.box(S-.004,y,e,S,y+.0045,e+x,E)})}function Xt(t){let n=e=>[[-m.w,.07,.012+e],[-m.w-.012,.062,.008+e],[-m.w-.016,.04,.004+e],[-m.w-.012,.014,.01+e],[-m.w-.024,.002,.03+e]];t.polyline(n(0),.0015,Tt,6),t.polyline(n(.0042),.0015,Pt,6)}function dt(){let t=new I;return t.box(0,0,M,l.w,l.h,l.d,E),t.box(-m.w,0,0,0,m.h,m.d,E),Ct(t),Ot(t),zt(t),Dt(t),Y(t,_t,l.w,l.d,.005),Y(t,It,m.w,m.d,.005),Gt(t),Wt(t),Xt(t),t.pack()}var V={yaw:-.94,pitch:.22,dist:.5},Ut=.02,Yt=.28,jt=1.5,qt=.2,Kt=1.2,lt=.007,Zt=14,pt={angle:1e-4,dist:1e-5};function $t(t,n,e,o){let a=1/t,r=1/(e-o),c=new Float32Array(16);return c[0]=a/n,c[5]=a,c[10]=(o+e)*r,c[11]=-1,c[14]=2*o*e*r,c}function Jt(t,n){let e=t[0]-n[0],o=t[1]-n[1],a=t[2]-n[2],r=Math.hypot(e,o,a)||1,c=e/r,i=o/r,d=a/r,s=Math.hypot(d,c)||1,u=d/s,v=-c/s,b=i*v,h=d*u-c*v,y=-i*u,f=new Float32Array(16);return f[0]=u,f[1]=b,f[2]=c,f[5]=h,f[6]=i,f[8]=v,f[9]=y,f[10]=d,f[12]=-(u*t[0]+v*t[2]),f[13]=-(b*t[0]+h*t[1]+y*t[2]),f[14]=-(c*t[0]+i*t[1]+d*t[2]),f[15]=1,f}function Qt(t,n){let e=new Float32Array(16);for(let o=0;o<4;o+=1)for(let a=0;a<4;a+=1)e[o*4+a]=(t[a]??0)*(n[o*4]??0)+(t[4+a]??0)*(n[o*4+1]??0)+(t[8+a]??0)*(n[o*4+2]??0)+(t[12+a]??0)*(n[o*4+3]??0);return e}var N=class{constructor(){this.target={...V};this.shown={...V};this.spinning=!0}get distance(){return this.target.dist}rotate(n,e){this.spinning=!1,this.target.yaw-=n*lt,this.target.pitch=Math.min(jt,Math.max(Ut,this.target.pitch-e*lt))}setDistance(n){this.spinning=!1,this.target.dist=Math.min(Kt,Math.max(qt,n))}zoomBy(n){this.setDistance(this.target.dist*n)}reset(){this.spinning=!1,Object.assign(this.target,V),this.target.yaw=V.yaw+Math.round((this.shown.yaw-V.yaw)/(2*Math.PI))*2*Math.PI}step(n,e){this.spinning&&!e&&(this.target.yaw+=Yt*n);let o=e?1:1-Math.exp(-n*Zt),a=this.spinning&&!e;for(let r of["yaw","pitch","dist"]){let c=this.target[r]-this.shown[r],i=r==="dist"?pt.dist:pt.angle;if(Math.abs(c)<i){this.shown[r]=this.target[r];continue}this.shown[r]+=c*o,a=!0}return a}frame(n){let{yaw:e,pitch:o,dist:a}=this.shown,r=Math.cos(o),c=[k[0]+a*r*Math.sin(e),k[1]+a*Math.sin(o),k[2]+a*r*Math.cos(e)],i=.38*Math.max(1,.8/n);return{viewProj:Qt($t(i,n,.05,20),Jt(c,k)),eye:c}}};var C=[.039,.039,.039],nn=1.5,K=4,bt=`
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
`,on=`${bt}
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
`,rn=`
attribute vec2 aXZ;
uniform mat4 uViewProj;
varying vec2 vXZ;
void main() {
  vXZ = aXZ;
  gl_Position = uViewProj * vec4(aXZ.x, 0.0, aXZ.y, 1.0);
}
`,an=`${bt}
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
`;function ft(t,n,e){let o=t.createShader(n);if(!o)throw new Error("shader");if(t.shaderSource(o,e),t.compileShader(o),!t.getShaderParameter(o,t.COMPILE_STATUS))throw t.deleteShader(o),new Error("shader");return o}function mt(t,n,e,o){let a=t.createProgram();if(!a)throw new Error("program");t.attachShader(a,ft(t,t.VERTEX_SHADER,n)),t.attachShader(a,ft(t,t.FRAGMENT_SHADER,e));for(let[r,c]of o.entries())t.bindAttribLocation(a,r,c);if(t.linkProgram(a),!t.getProgramParameter(a,t.LINK_STATUS))throw t.deleteProgram(a),new Error("program");return a}function Z(t,n,e){let o=t.createBuffer();return t.bindBuffer(n,o),t.bufferData(n,e,t.STATIC_DRAW),o}function ht(t){let n=mt(t,en,on,["aPos","aNrm","aSurf"]),e=mt(t,rn,an,["aXZ"]),o=dt(),a=Z(t,t.ARRAY_BUFFER,o.data),r=Z(t,t.ELEMENT_ARRAY_BUFFER,o.indices),c=nn,i=Z(t,t.ARRAY_BUFFER,new Float32Array([-c,-c,c,-c,-c,c,c,c])),d=t.getUniformLocation(n,"uViewProj"),s=t.getUniformLocation(n,"uEye"),u=t.getUniformLocation(e,"uViewProj");return t.useProgram(e),t.uniform4fv(t.getUniformLocation(e,"uTower"),j.tower),t.uniform4fv(t.getUniformLocation(e,"uWing"),j.wing),t.uniform2f(t.getUniformLocation(e,"uCenter"),k[0],k[2]),t.uniform3fv(t.getUniformLocation(e,"uBackground"),C),t.enable(t.DEPTH_TEST),t.clearColor(C[0],C[1],C[2],1),t.enableVertexAttribArray(0),{draw(v,b){t.clear(t.COLOR_BUFFER_BIT|t.DEPTH_BUFFER_BIT),t.useProgram(e),t.uniformMatrix4fv(u,!1,v),t.bindBuffer(t.ARRAY_BUFFER,i),t.vertexAttribPointer(0,2,t.FLOAT,!1,0,0),t.drawArrays(t.TRIANGLE_STRIP,0,4),t.enableVertexAttribArray(1),t.enableVertexAttribArray(2),t.useProgram(n),t.uniformMatrix4fv(d,!1,v),t.uniform3fv(s,b),t.bindBuffer(t.ARRAY_BUFFER,a);let h=10*K;t.vertexAttribPointer(0,3,t.FLOAT,!1,h,0),t.vertexAttribPointer(1,3,t.FLOAT,!1,h,3*K),t.vertexAttribPointer(2,4,t.FLOAT,!1,h,6*K),t.bindBuffer(t.ELEMENT_ARRAY_BUFFER,r),t.drawElements(t.TRIANGLES,o.indices.length,t.UNSIGNED_SHORT,0),t.disableVertexAttribArray(1),t.disableVertexAttribArray(2)}}}var vt=`.rack-view {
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
`;var sn=.0011,un=.05,dn=2,_=null,$=null;function w(t,n,e){let o=document.createElement(t);return n&&(o.className=n),e!=null&&(o.textContent=e),o}function ln(){if(document.getElementById("rackStyle"))return;let t=document.createElement("style");t.id="rackStyle",t.textContent=vt,document.head.appendChild(t)}function yt(t){let n=t.canvas.getContext("webgl",{alpha:!1,antialias:!0,depth:!0,stencil:!1,powerPreference:"low-power"});try{t.scene=n?ht(n):null}catch{t.scene=null}t.fallback.hidden=t.scene!==null}function pn(t){let n=t.canvas.getContext("webgl"),e=t.scene;if(!n||!e||n.isContextLost())return;let o=t.canvas.clientWidth,a=t.canvas.clientHeight;if(o<2||a<2)return;let r=Math.min(window.devicePixelRatio||1,dn),c=Math.floor(o*r),i=Math.floor(a*r);(t.canvas.width!==c||t.canvas.height!==i)&&(t.canvas.width=c,t.canvas.height=i),n.viewport(0,0,c,i);let{viewProj:d,eye:s}=t.orbit.frame(o/a);e.draw(d,s)}function Et(t,n){if(t.raf=0,!t.open||document.hidden)return;let e=Math.min((n-t.lastFrame)/1e3,un);t.lastFrame=n;let o=window.matchMedia("(prefers-reduced-motion: reduce)").matches,a=t.orbit.step(e,o);pn(t),a&&(t.raf=requestAnimationFrame(r=>Et(t,r)))}function T(t){t.raf||!t.open||document.hidden||(t.lastFrame=performance.now(),t.raf=requestAnimationFrame(n=>Et(t,n)))}function gt(t){let[n,e]=[...t.values()];return!n||!e?null:Math.hypot(n.x-e.x,n.y-e.y)}function fn(t,n){t.canvas.setPointerCapture(n.pointerId),t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let e=gt(t.pointers);e&&(t.pinch={span:e,dist:t.orbit.distance})}function mn(t,n){let e=t.pointers.get(n.pointerId);if(!e)return;t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let o=gt(t.pointers);t.pinch&&o?t.orbit.setDistance(t.pinch.dist*(t.pinch.span/o)):t.orbit.rotate(n.clientX-e.x,n.clientY-e.y),T(t)}function xt(t,n){t.pointers.delete(n.pointerId),t.pointers.size<2&&(t.pinch=null),t.canvas.hasPointerCapture(n.pointerId)&&t.canvas.releasePointerCapture(n.pointerId)}function bn(t,n){n.preventDefault();let e=n.deltaMode===1?16:n.deltaMode===2?window.innerHeight:1;t.orbit.zoomBy(Math.exp(n.deltaY*e*sn)),T(t)}function Rt(t){t.key!=="Escape"||!_?.open||(t.preventDefault(),t.stopPropagation(),J())}function wt(t){let n=document.querySelector(".app");n instanceof HTMLElement&&(n.inert=t)}function At(t){let n=document.getElementById("rackLink");n&&n.setAttribute("aria-expanded",t?"true":"false")}function hn(){ln();let t=w("div","rack-view");t.id="rackView",t.hidden=!0,t.setAttribute("role","dialog"),t.setAttribute("aria-modal","true"),t.setAttribute("aria-label","Raspberry Pi rack");let n=w("canvas");n.width=2,n.height=2;let e=w("p","rack-fallback","WebGL is unavailable in this browser, so the rack cannot be shown.");e.hidden=!0;let o=w("div","rack-bar"),a=w("p","rack-title","Raspberry Pi rack"),r=w("div","rack-actions"),c=w("button","rack-btn","Reset view");c.type="button";let i=w("button","rack-btn rack-close","\xD7");i.type="button",i.setAttribute("aria-label","Close rack"),r.append(c,i),o.append(a,r);let d=w("p","rack-hint","Drag to orbit \xB7 scroll or pinch to zoom");t.append(n,e,o,d),document.body.append(t);let s={root:t,canvas:n,fallback:e,closeBtn:i,scene:null,orbit:new N,open:!1,raf:0,lastFrame:0,pointers:new Map,pinch:null};return n.addEventListener("pointerdown",u=>fn(s,u)),n.addEventListener("pointermove",u=>mn(s,u)),n.addEventListener("pointerup",u=>xt(s,u)),n.addEventListener("pointercancel",u=>xt(s,u)),n.addEventListener("wheel",u=>bn(s,u),{passive:!1}),n.addEventListener("webglcontextlost",u=>{u.preventDefault(),s.scene=null,s.fallback.hidden=!1}),n.addEventListener("webglcontextrestored",()=>{yt(s),T(s)}),c.addEventListener("click",()=>{s.orbit.reset(),T(s)}),i.addEventListener("click",()=>J()),new ResizeObserver(()=>T(s)).observe(t),document.addEventListener("visibilitychange",()=>T(s)),yt(s),s}function vn(){let t=_??hn();_=t,!t.open&&($=document.activeElement instanceof HTMLElement?document.activeElement:null,t.open=!0,t.root.hidden=!1,wt(!0),At(!0),document.addEventListener("keydown",Rt,!0),t.closeBtn.focus(),T(t))}function J(){let t=_;if(!t?.open)return;t.open=!1,t.raf&&cancelAnimationFrame(t.raf),t.raf=0,t.pointers.clear(),t.pinch=null,t.root.hidden=!0,document.removeEventListener("keydown",Rt,!0),wt(!1),At(!1);let n=$??document.getElementById("rackLink");$=null,n instanceof HTMLElement&&n.focus()}function Fn(){_?.open?J():vn()}export{Fn as toggleRack};
