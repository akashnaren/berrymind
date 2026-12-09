function N(t,n){return[t[1]*n[2]-t[2]*n[1],t[2]*n[0]-t[0]*n[2],t[0]*n[1]-t[1]*n[0]]}function g(t){let n=Math.hypot(t[0],t[1],t[2])||1;return[t[0]/n,t[1]/n,t[2]/n]}function C(t,n,e){let o=Math.cos(e),i=Math.sin(e),r=Math.cos(n),a=Math.sin(n),c=g([a*o,i,r*o]),d=g([r,0,-a]),u=g(N(c,d));return{origin:t,x:d,y:u,z:c}}function P(t,n){return[t.origin[0]+n[0]*t.x[0]+n[1]*t.y[0]+n[2]*t.z[0],t.origin[1]+n[0]*t.x[1]+n[1]*t.y[1]+n[2]*t.z[1],t.origin[2]+n[0]*t.x[2]+n[1]*t.y[2]+n[2]*t.z[2]]}var mt={origin:[0,0,0],x:[1,0,0],y:[0,1,0],z:[0,0,1]},F=class{constructor(){this.pos=[];this.nrm=[];this.col=[];this.idx=[]}box(n,e,o,i,r,a,c){this.orientedBox(mt,[(n+i)/2,(e+r)/2,(o+a)/2],[Math.abs(i-n),Math.abs(r-e),Math.abs(a-o)],c)}orientedBox(n,e,o,i){let r=o[0]/2,a=o[1]/2,c=o[2]/2,d=[{n:[0,0,1],corners:[[-r,-a,c],[r,-a,c],[r,a,c],[-r,a,c]]},{n:[0,0,-1],corners:[[r,-a,-c],[-r,-a,-c],[-r,a,-c],[r,a,-c]]},{n:[1,0,0],corners:[[r,-a,c],[r,-a,-c],[r,a,-c],[r,a,c]]},{n:[-1,0,0],corners:[[-r,-a,-c],[-r,-a,c],[-r,a,c],[-r,a,-c]]},{n:[0,1,0],corners:[[-r,a,c],[r,a,c],[r,a,-c],[-r,a,-c]]},{n:[0,-1,0],corners:[[-r,-a,-c],[r,-a,-c],[r,-a,c],[-r,-a,c]]}];for(let u of d){let s=g([u.n[0]*n.x[0]+u.n[1]*n.y[0]+u.n[2]*n.z[0],u.n[0]*n.x[1]+u.n[1]*n.y[1]+u.n[2]*n.z[1],u.n[0]*n.x[2]+u.n[1]*n.y[2]+u.n[2]*n.z[2]]),[f,p,m,h]=u.corners.map(l=>P(n,[e[0]+l[0],e[1]+l[1],e[2]+l[2]]));f&&p&&m&&h&&this.quad([f,p,m,h],s,i)}}quad(n,e,o){let i=this.pos.length/3;for(let r of n)this.pos.push(r[0],r[1],r[2]),this.nrm.push(e[0],e[1],e[2]),this.col.push(o[0],o[1],o[2],o[3]);this.idx.push(i,i+1,i+2,i,i+2,i+3)}tube(n,e,o,i,r,a,c){let d=[e[0]-n[0],e[1]-n[1],e[2]-n[2]];if(Math.hypot(d[0],d[1],d[2])<1e-6)return;let s=g(d),f=Math.abs(s[1])<.85?[0,1,0]:[1,0,0],p=g(N(f,s)),m=g(N(s,p)),h=b=>{let x=this.pos.length/3;for(let I=0;I<r;I+=1){let j=I/r*Math.PI*2,O=Math.cos(j),B=Math.sin(j),A=g([p[0]*O+m[0]*B,p[1]*O+m[1]*B,p[2]*O+m[2]*B]);this.pos.push(b[0]+A[0]*o,b[1]+A[1]*o,b[2]+A[2]*o),this.nrm.push(A[0],A[1],A[2]),this.col.push(i[0],i[1],i[2],i[3])}return x},l=h(n),k=h(e);for(let b=0;b<r;b+=1){let x=(b+1)%r;this.idx.push(l+b,l+x,k+x,l+b,k+x,k+b)}a&&this.cap(n,p,m,[-s[0],-s[1],-s[2]],o,i,r),c&&this.cap(e,p,m,s,o,i,r)}polyline(n,e,o,i=8){for(let r=0;r<n.length-1;r+=1){let a=n[r],c=n[r+1];!a||!c||this.tube(a,c,e,o,i,r===0,r===n.length-2)}}pack(){let n=this.pos.length/3;if(n>65535)throw new Error("rack mesh is too large");let e=new Float32Array(n*10);for(let o=0;o<n;o+=1){let i=o*10;e.set(this.pos.slice(o*3,o*3+3),i),e.set(this.nrm.slice(o*3,o*3+3),i+3),e.set(this.col.slice(o*4,o*4+4),i+6)}return{data:e,indices:Uint16Array.from(this.idx)}}cap(n,e,o,i,r,a,c){let d=this.pos.length/3,u=s=>{this.pos.push(s[0],s[1],s[2]),this.nrm.push(i[0],i[1],i[2]),this.col.push(a[0],a[1],a[2],a[3])};u(n);for(let s=0;s<c;s+=1){let f=s/c*Math.PI*2,p=Math.cos(f),m=Math.sin(f);u([n[0]+(e[0]*p+o[0]*m)*r,n[1]+(e[1]*p+o[1]*m)*r,n[2]+(e[2]*p+o[2]*m)*r])}for(let s=0;s<c;s+=1)this.idx.push(d,d+1+s,d+1+(s+1)%c)}};var S=[.3,.35,.44,.05],ft=[.19,.22,.28,.08],Z=[.055,.062,.08,0],ht=[.02,.02,.025,0],K=[.74,.76,.79,.7],z=[.04,.042,.048,.8],bt=[.25,.95,.42,0],vt=[.72,.1,.1,.3],yt=[.86,.86,.86,.3],y={w:.094,d:.13,h:.197},v={w:.057,d:.085,h:.183},q=.003,T=3e-4,G={tower:[0,0,y.w,y.d],wing:[-v.w,0,0,v.d]},R=[.018,.092,.06],xt={origin:[-v.w,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},Et={origin:[-v.w,0,v.d],u:[1,0,0],v:[0,1,0],normal:[0,0,1]},gt={origin:[0,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},Rt=[[.65,.85],[.34,.52],[.05,.24]],kt=[{top:.06,bottom:.39,inset:.11,portRow:.7,covered:!1},{top:.4,bottom:.69,inset:.14,portRow:.7,covered:!1},{top:.7,bottom:.965,inset:.17,portRow:.8,covered:!0}],wt=[{yaw:.1,pitch:0,led:!0},{yaw:.12,pitch:-.04,led:!1,antenna:{yaw:.35,pitch:.5,length:.095}},{yaw:.15,pitch:-.26,led:!1,antenna:{yaw:.28,pitch:-.08,length:.1}}];function D(t,n,e,o,i,r){let a=(c,d)=>[n.origin[0]+n.u[0]*c+n.v[0]*d+n.normal[0]*T,n.origin[1]+n.u[1]*c+n.v[1]*d+n.normal[1]*T,n.origin[2]+n.u[2]*c+n.v[2]*d+n.normal[2]*T];t.quad([a(e,i),a(o,i),a(o,r),a(e,r)],n.normal,Z)}function $(t,n,e,o,i,r,a){t.quad([[n,e,r],[o,e,r],[o,i,r],[n,i,r]],[0,0,1],a)}function At(t){for(let n of[.018,.047])for(let e=0;e<30;e+=1){let o=.014+e*.0053;D(t,xt,n-.0042,n+.0042,o,o+.0022)}for(let[n,e]of Rt){let o=(e-n)*y.h/7;for(let i=0;i<7;i+=1){let r=n*y.h+i*o;D(t,Et,.008,v.w-.004,r,r+o*.5),D(t,gt,v.d+.004,y.d-.012,r,r+o*.5)}}}function H(t,n,e,o,i,r){let a=y.d+q;t.box(n-o/2,e-i/2,a,n+o/2,e+i/2,a+.002,K);let c=.0016,d=(i-c*(r+1))/r;for(let u=0;u<r;u+=1){let s=e+i/2-c-u*(d+c);$(t,n-o/2+c,s-d,n+o/2-c,s,a+.002+T,ht)}}function St(t,n,e){let o=C(n,e.yaw,e.pitch),i=.012,r=.034;if(t.orientedBox(o,[0,0,i/2],[.012,.0045,i],K),t.orientedBox(o,[0,0,i+r/2],[.018,.008,r],z),e.led&&t.orientedBox(o,[-.0055,.0042,i+.007],[.0022,6e-4,.0022],bt),!e.antenna)return;let a=P(o,[0,0,i+r]),c=P(o,[0,0,i+r+.006]);t.tube(a,c,.0042,z,10,!1,!1);let d=C(c,e.antenna.yaw,e.antenna.pitch);t.tube(c,P(d,[0,0,e.antenna.length]),.0036,z,10,!0,!0)}function Pt(t){let n=y.d,e=n+q;kt.forEach((o,i)=>{let r=y.w*o.inset,a=y.w*.97,c=y.h*(1-o.top),d=y.h*(1-o.bottom),u=a-r,s=c-d;$(t,r-.0016,d-.0016,a+.0016,c+.0016,n+T,Z),t.box(r,d,n,a,c,e,S);let f=c-s*o.portRow,p=x=>r+u*x;H(t,p(.245),f,.016,.0135,1),H(t,p(.573),f,.0135,.0155,2),H(t,p(.844),f,.0135,.0155,2);let m=wt[i];if(m){let x=o.covered?-.0039:.0039;St(t,[p(.844),f+x,e+.002],m)}o.covered&&t.box(r-.002,c-s*.58,e,a+.002,c+.001,e+.006,ft);let h=c-s*.19-.0022,l=r+u*.2,k=r+u*.96,b=o.covered?.011:.008;t.box(l,h,e+b-.0045,k,h+.0045,e+b,S),t.box(l,h,e,l+.004,h+.0045,e+b,S),t.box(k-.004,h,e,k,h+.0045,e+b,S)})}function Tt(t){let n=e=>[[-v.w,.07,.012+e],[-v.w-.012,.062,.008+e],[-v.w-.016,.04,.004+e],[-v.w-.012,.014,.01+e],[-v.w-.024,.002,.03+e]];t.polyline(n(0),.0015,vt,6),t.polyline(n(.0042),.0015,yt,6)}function J(){let t=new F;return t.box(0,0,0,y.w,y.h,y.d,S),t.box(-v.w,0,0,0,v.h,v.d,S),At(t),Pt(t),Tt(t),t.pack()}var M={yaw:-.94,pitch:.22,dist:.5},Mt=.03,Vt=1.5,Ft=.2,Lt=1.2,Q=.007,_t=14,tt={angle:1e-4,dist:1e-5};function It(t,n,e,o){let i=1/t,r=1/(e-o),a=new Float32Array(16);return a[0]=i/n,a[5]=i,a[10]=(o+e)*r,a[11]=-1,a[14]=2*o*e*r,a}function Ot(t,n){let e=t[0]-n[0],o=t[1]-n[1],i=t[2]-n[2],r=Math.hypot(e,o,i)||1,a=e/r,c=o/r,d=i/r,u=Math.hypot(d,a)||1,s=d/u,f=-a/u,p=c*f,m=d*s-a*f,h=-c*s,l=new Float32Array(16);return l[0]=s,l[1]=p,l[2]=a,l[5]=m,l[6]=c,l[8]=f,l[9]=h,l[10]=d,l[12]=-(s*t[0]+f*t[2]),l[13]=-(p*t[0]+m*t[1]+h*t[2]),l[14]=-(a*t[0]+c*t[1]+d*t[2]),l[15]=1,l}function Bt(t,n){let e=new Float32Array(16);for(let o=0;o<4;o+=1)for(let i=0;i<4;i+=1)e[o*4+i]=(t[i]??0)*(n[o*4]??0)+(t[4+i]??0)*(n[o*4+1]??0)+(t[8+i]??0)*(n[o*4+2]??0)+(t[12+i]??0)*(n[o*4+3]??0);return e}var L=class{constructor(){this.target={...M};this.shown={...M}}get distance(){return this.target.dist}rotate(n,e){this.target.yaw-=n*Q,this.target.pitch=Math.min(Vt,Math.max(Mt,this.target.pitch-e*Q))}setDistance(n){this.target.dist=Math.min(Lt,Math.max(Ft,n))}zoomBy(n){this.setDistance(this.target.dist*n)}reset(){Object.assign(this.target,M),this.target.yaw=M.yaw+Math.round((this.shown.yaw-M.yaw)/(2*Math.PI))*2*Math.PI}step(n,e){let o=e?1:1-Math.exp(-n*_t),i=!1;for(let r of["yaw","pitch","dist"]){let a=this.target[r]-this.shown[r],c=r==="dist"?tt.dist:tt.angle;if(Math.abs(a)<c){this.shown[r]=this.target[r];continue}this.shown[r]+=a*o,i=!0}return i}frame(n){let{yaw:e,pitch:o,dist:i}=this.shown,r=Math.cos(o),a=[R[0]+i*r*Math.sin(e),R[1]+i*Math.sin(o),R[2]+i*r*Math.cos(e)],c=.38*Math.max(1,.8/n);return{viewProj:Bt(It(c,n,.05,20),Ot(a,R)),eye:a}}};var _=[.039,.039,.039],Ct=1.5,X=4,ot=`
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
`,zt=`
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
`,Dt=`${ot}
uniform vec3 uEye;
varying vec3 vPos;
varying vec3 vNrm;
varying vec4 vSurf;
void main() {
  vec3 n = normalize(vNrm);
  vec3 v = normalize(uEye - vPos);
  vec3 key = normalize(vec3(-0.45, 0.85, 0.55));
  vec3 fill = normalize(vec3(0.7, 0.25, 0.6));
  vec3 light = mix(vec3(0.13, 0.13, 0.15), vec3(0.42, 0.46, 0.56), n.y * 0.5 + 0.5);
  light += vec3(1.0, 0.96, 0.9) * 0.62 * max(dot(n, key), 0.0);
  light += vec3(0.5, 0.6, 0.9) * 0.16 * max(dot(n, fill), 0.0);
  float grounded = mix(0.62, 1.0, smoothstep(0.0, 0.07, vPos.y));
  float gloss = vSurf.a;
  float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0);
  vec3 color = vSurf.rgb * light * grounded;
  color += gloss * 0.55 * pow(max(dot(n, normalize(key + v)), 0.0), 40.0);
  color += rim * (0.05 + 0.1 * gloss) * vec3(0.55, 0.65, 1.0);
  gl_FragColor = vec4(color, 1.0);
}
`,Ht=`
attribute vec2 aXZ;
uniform mat4 uViewProj;
varying vec2 vXZ;
void main() {
  vXZ = aXZ;
  gl_Position = uViewProj * vec4(aXZ.x, 0.0, aXZ.y, 1.0);
}
`,Gt=`${ot}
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
`;function nt(t,n,e){let o=t.createShader(n);if(!o)throw new Error("shader");if(t.shaderSource(o,e),t.compileShader(o),!t.getShaderParameter(o,t.COMPILE_STATUS))throw t.deleteShader(o),new Error("shader");return o}function et(t,n,e,o){let i=t.createProgram();if(!i)throw new Error("program");t.attachShader(i,nt(t,t.VERTEX_SHADER,n)),t.attachShader(i,nt(t,t.FRAGMENT_SHADER,e));for(let[r,a]of o.entries())t.bindAttribLocation(i,r,a);if(t.linkProgram(i),!t.getProgramParameter(i,t.LINK_STATUS))throw t.deleteProgram(i),new Error("program");return i}function U(t,n,e){let o=t.createBuffer();return t.bindBuffer(n,o),t.bufferData(n,e,t.STATIC_DRAW),o}function rt(t){let n=et(t,zt,Dt,["aPos","aNrm","aSurf"]),e=et(t,Ht,Gt,["aXZ"]),o=J(),i=U(t,t.ARRAY_BUFFER,o.data),r=U(t,t.ELEMENT_ARRAY_BUFFER,o.indices),a=Ct,c=U(t,t.ARRAY_BUFFER,new Float32Array([-a,-a,a,-a,-a,a,a,a])),d=t.getUniformLocation(n,"uViewProj"),u=t.getUniformLocation(n,"uEye"),s=t.getUniformLocation(e,"uViewProj");return t.useProgram(e),t.uniform4fv(t.getUniformLocation(e,"uTower"),G.tower),t.uniform4fv(t.getUniformLocation(e,"uWing"),G.wing),t.uniform2f(t.getUniformLocation(e,"uCenter"),R[0],R[2]),t.uniform3fv(t.getUniformLocation(e,"uBackground"),_),t.enable(t.DEPTH_TEST),t.clearColor(_[0],_[1],_[2],1),t.enableVertexAttribArray(0),{draw(f,p){t.clear(t.COLOR_BUFFER_BIT|t.DEPTH_BUFFER_BIT),t.useProgram(e),t.uniformMatrix4fv(s,!1,f),t.bindBuffer(t.ARRAY_BUFFER,c),t.vertexAttribPointer(0,2,t.FLOAT,!1,0,0),t.drawArrays(t.TRIANGLE_STRIP,0,4),t.enableVertexAttribArray(1),t.enableVertexAttribArray(2),t.useProgram(n),t.uniformMatrix4fv(d,!1,f),t.uniform3fv(u,p),t.bindBuffer(t.ARRAY_BUFFER,i);let m=10*X;t.vertexAttribPointer(0,3,t.FLOAT,!1,m,0),t.vertexAttribPointer(1,3,t.FLOAT,!1,m,3*X),t.vertexAttribPointer(2,4,t.FLOAT,!1,m,6*X),t.bindBuffer(t.ELEMENT_ARRAY_BUFFER,r),t.drawElements(t.TRIANGLES,o.indices.length,t.UNSIGNED_SHORT,0),t.disableVertexAttribArray(1),t.disableVertexAttribArray(2)}}}var at=`.rack-view {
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
`;var Ut=.0011,Wt=.05,Yt=2,V=null,W=null;function E(t,n,e){let o=document.createElement(t);return n&&(o.className=n),e!=null&&(o.textContent=e),o}function jt(){if(document.getElementById("rackStyle"))return;let t=document.createElement("style");t.id="rackStyle",t.textContent=at,document.head.appendChild(t)}function it(t){let n=t.canvas.getContext("webgl",{alpha:!1,antialias:!0,depth:!0,stencil:!1,powerPreference:"low-power"});try{t.scene=n?rt(n):null}catch{t.scene=null}t.fallback.hidden=t.scene!==null}function Zt(t){let n=t.canvas.getContext("webgl"),e=t.scene;if(!n||!e||n.isContextLost())return;let o=t.canvas.clientWidth,i=t.canvas.clientHeight;if(o<2||i<2)return;let r=Math.min(window.devicePixelRatio||1,Yt),a=Math.floor(o*r),c=Math.floor(i*r);(t.canvas.width!==a||t.canvas.height!==c)&&(t.canvas.width=a,t.canvas.height=c),n.viewport(0,0,a,c);let{viewProj:d,eye:u}=t.orbit.frame(o/i);e.draw(d,u)}function st(t,n){if(t.raf=0,!t.open||document.hidden)return;let e=Math.min((n-t.lastFrame)/1e3,Wt);t.lastFrame=n;let o=window.matchMedia("(prefers-reduced-motion: reduce)").matches,i=t.orbit.step(e,o);Zt(t),i&&(t.raf=requestAnimationFrame(r=>st(t,r)))}function w(t){t.raf||!t.open||document.hidden||(t.lastFrame=performance.now(),t.raf=requestAnimationFrame(n=>st(t,n)))}function ut(t){let[n,e]=[...t.values()];return!n||!e?null:Math.hypot(n.x-e.x,n.y-e.y)}function Kt(t,n){t.canvas.setPointerCapture(n.pointerId),t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let e=ut(t.pointers);e&&(t.pinch={span:e,dist:t.orbit.distance})}function qt(t,n){let e=t.pointers.get(n.pointerId);if(!e)return;t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let o=ut(t.pointers);t.pinch&&o?t.orbit.setDistance(t.pinch.dist*(t.pinch.span/o)):t.orbit.rotate(n.clientX-e.x,n.clientY-e.y),w(t)}function ct(t,n){t.pointers.delete(n.pointerId),t.pointers.size<2&&(t.pinch=null),t.canvas.hasPointerCapture(n.pointerId)&&t.canvas.releasePointerCapture(n.pointerId)}function $t(t,n){n.preventDefault();let e=n.deltaMode===1?16:n.deltaMode===2?window.innerHeight:1;t.orbit.zoomBy(Math.exp(n.deltaY*e*Ut)),w(t)}function dt(t){t.key!=="Escape"||!V?.open||(t.preventDefault(),t.stopPropagation(),Y())}function lt(t){let n=document.querySelector(".app");n instanceof HTMLElement&&(n.inert=t)}function pt(t){let n=document.getElementById("rackLink");n&&n.setAttribute("aria-expanded",t?"true":"false")}function Jt(){jt();let t=E("div","rack-view");t.id="rackView",t.hidden=!0,t.setAttribute("role","dialog"),t.setAttribute("aria-modal","true"),t.setAttribute("aria-label","Raspberry Pi rack");let n=E("canvas");n.width=2,n.height=2;let e=E("p","rack-fallback","WebGL is unavailable in this browser, so the rack cannot be shown.");e.hidden=!0;let o=E("div","rack-bar"),i=E("p","rack-title","Raspberry Pi rack"),r=E("div","rack-actions"),a=E("button","rack-btn","Reset view");a.type="button";let c=E("button","rack-btn rack-close","\xD7");c.type="button",c.setAttribute("aria-label","Close rack"),r.append(a,c),o.append(i,r);let d=E("p","rack-hint","Drag to orbit \xB7 scroll or pinch to zoom");t.append(n,e,o,d),document.body.append(t);let u={root:t,canvas:n,fallback:e,closeBtn:c,scene:null,orbit:new L,open:!1,raf:0,lastFrame:0,pointers:new Map,pinch:null};return n.addEventListener("pointerdown",s=>Kt(u,s)),n.addEventListener("pointermove",s=>qt(u,s)),n.addEventListener("pointerup",s=>ct(u,s)),n.addEventListener("pointercancel",s=>ct(u,s)),n.addEventListener("wheel",s=>$t(u,s),{passive:!1}),n.addEventListener("webglcontextlost",s=>{s.preventDefault(),u.scene=null,u.fallback.hidden=!1}),n.addEventListener("webglcontextrestored",()=>{it(u),w(u)}),a.addEventListener("click",()=>{u.orbit.reset(),w(u)}),c.addEventListener("click",()=>Y()),new ResizeObserver(()=>w(u)).observe(t),document.addEventListener("visibilitychange",()=>w(u)),it(u),u}function Qt(){let t=V??Jt();V=t,!t.open&&(W=document.activeElement instanceof HTMLElement?document.activeElement:null,t.open=!0,t.root.hidden=!1,lt(!0),pt(!0),document.addEventListener("keydown",dt,!0),t.closeBtn.focus(),w(t))}function Y(){let t=V;if(!t?.open)return;t.open=!1,t.raf&&cancelAnimationFrame(t.raf),t.raf=0,t.pointers.clear(),t.pinch=null,t.root.hidden=!0,document.removeEventListener("keydown",dt,!0),lt(!1),pt(!1);let n=W??document.getElementById("rackLink");W=null,n instanceof HTMLElement&&n.focus()}function mn(){V?.open?Y():Qt()}export{mn as toggleRack};
