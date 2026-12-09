function H(t,n){return[t[1]*n[2]-t[2]*n[1],t[2]*n[0]-t[0]*n[2],t[0]*n[1]-t[1]*n[0]]}function k(t){let n=Math.hypot(t[0],t[1],t[2])||1;return[t[0]/n,t[1]/n,t[2]/n]}function G(t,n,o){let e=Math.cos(o),r=Math.sin(o),c=Math.cos(n),a=Math.sin(n),i=k([a*e,r,c*e]),d=k([c,0,-a]),s=k(H(i,d));return{origin:t,x:d,y:s,z:i}}function F(t,n){return[t.origin[0]+n[0]*t.x[0]+n[1]*t.y[0]+n[2]*t.z[0],t.origin[1]+n[0]*t.x[1]+n[1]*t.y[1]+n[2]*t.z[1],t.origin[2]+n[0]*t.x[2]+n[1]*t.y[2]+n[2]*t.z[2]]}var Tt={origin:[0,0,0],x:[1,0,0],y:[0,1,0],z:[0,0,1]},I=class{constructor(){this.pos=[];this.nrm=[];this.col=[];this.idx=[]}box(n,o,e,r,c,a,i){this.orientedBox(Tt,[(n+r)/2,(o+c)/2,(e+a)/2],[Math.abs(r-n),Math.abs(c-o),Math.abs(a-e)],i)}orientedBox(n,o,e,r){let c=e[0]/2,a=e[1]/2,i=e[2]/2,d=[{n:[0,0,1],corners:[[-c,-a,i],[c,-a,i],[c,a,i],[-c,a,i]]},{n:[0,0,-1],corners:[[c,-a,-i],[-c,-a,-i],[-c,a,-i],[c,a,-i]]},{n:[1,0,0],corners:[[c,-a,i],[c,-a,-i],[c,a,-i],[c,a,i]]},{n:[-1,0,0],corners:[[-c,-a,-i],[-c,-a,i],[-c,a,i],[-c,a,-i]]},{n:[0,1,0],corners:[[-c,a,i],[c,a,i],[c,a,-i],[-c,a,-i]]},{n:[0,-1,0],corners:[[-c,-a,-i],[c,-a,-i],[c,-a,i],[-c,-a,i]]}];for(let s of d){let u=k([s.n[0]*n.x[0]+s.n[1]*n.y[0]+s.n[2]*n.z[0],s.n[0]*n.x[1]+s.n[1]*n.y[1]+s.n[2]*n.z[1],s.n[0]*n.x[2]+s.n[1]*n.y[2]+s.n[2]*n.z[2]]),[b,h,p,y]=s.corners.map(m=>F(n,[o[0]+m[0],o[1]+m[1],o[2]+m[2]]));b&&h&&p&&y&&this.quad([b,h,p,y],u,r)}}quad(n,o,e){let r=this.pos.length/3;for(let c of n)this.pos.push(c[0],c[1],c[2]),this.nrm.push(o[0],o[1],o[2]),this.col.push(e[0],e[1],e[2],e[3]);this.idx.push(r,r+1,r+2,r,r+2,r+3)}tube(n,o,e,r,c,a,i){let d=[o[0]-n[0],o[1]-n[1],o[2]-n[2]];if(Math.hypot(d[0],d[1],d[2])<1e-6)return;let u=k(d),b=Math.abs(u[1])<.85?[0,1,0]:[1,0,0],h=k(H(b,u)),p=k(H(u,h)),y=x=>{let M=this.pos.length/3;for(let z=0;z<c;z+=1){let Q=z/c*Math.PI*2,D=Math.cos(Q),W=Math.sin(Q),T=k([h[0]*D+p[0]*W,h[1]*D+p[1]*W,h[2]*D+p[2]*W]);this.pos.push(x[0]+T[0]*e,x[1]+T[1]*e,x[2]+T[2]*e),this.nrm.push(T[0],T[1],T[2]),this.col.push(r[0],r[1],r[2],r[3])}return M},m=y(n),A=y(o);for(let x=0;x<c;x+=1){let M=(x+1)%c;this.idx.push(m+x,m+M,A+M,m+x,A+M,A+x)}a&&this.cap(n,h,p,[-u[0],-u[1],-u[2]],e,r,c),i&&this.cap(o,h,p,u,e,r,c)}polyline(n,o,e,r=8){for(let c=0;c<n.length-1;c+=1){let a=n[c],i=n[c+1];!a||!i||this.tube(a,i,o,e,r,c===0,c===n.length-2)}}pack(){let n=this.pos.length/3;if(n>65535)throw new Error("rack mesh is too large");let o=new Float32Array(n*10);for(let e=0;e<n;e+=1){let r=e*10;o.set(this.pos.slice(e*3,e*3+3),r),o.set(this.nrm.slice(e*3,e*3+3),r+3),o.set(this.col.slice(e*4,e*4+4),r+6)}return{data:o,indices:Uint16Array.from(this.idx)}}cap(n,o,e,r,c,a,i){let d=this.pos.length/3,s=u=>{this.pos.push(u[0],u[1],u[2]),this.nrm.push(r[0],r[1],r[2]),this.col.push(a[0],a[1],a[2],a[3])};s(n);for(let u=0;u<i;u+=1){let b=u/i*Math.PI*2,h=Math.cos(b),p=Math.sin(b);s([n[0]+(o[0]*h+e[0]*p)*c,n[1]+(o[1]*h+e[1]*p)*c,n[2]+(o[2]*h+e[2]*p)*c])}for(let u=0;u<i;u+=1)this.idx.push(d,d+1+u,d+1+(u+1)%i)}};var E=[.3,.35,.44,.05],X=[.19,.22,.28,.08],ct=[.055,.062,.08,0],at=[.02,.02,.025,0],it=[.74,.76,.79,.7],B=[.04,.042,.048,.8],Pt=[.72,.1,.1,.3],Mt=[.86,.86,.86,.3],V=[.14,.155,.19,.02],Ft=[.05,.28,.16,.35],l={w:.094,d:.13,h:.197},v={w:.057,d:.085,h:.183},st=.003,f=3e-4,j={tower:[0,0,l.w,l.d],wing:[-v.w,0,0,v.d]},S=[.018,.092,.06],Vt={origin:[-v.w,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},Lt={origin:[-v.w,0,v.d],u:[1,0,0],v:[0,1,0],normal:[0,0,1]},_t={origin:[0,0,0],u:[0,0,1],v:[0,1,0],normal:[-1,0,0]},tt={origin:[l.w,0,0],u:[0,0,1],v:[0,1,0],normal:[1,0,0]},nt={origin:[-v.w,0,0],u:[1,0,0],v:[0,1,0],normal:[0,0,-1]},It={origin:[0,l.h,0],u:[1,0,0],v:[0,0,1],normal:[0,1,0]},Bt={origin:[-v.w,v.h,0],u:[1,0,0],v:[0,0,1],normal:[0,1,0]},P=.016,O=.008,ot=.004,ut=[[.65,.85],[.34,.52],[.05,.24]],q=[{top:.06,bottom:.39,inset:.11,portRow:.7,covered:!1},{top:.4,bottom:.69,inset:.14,portRow:.7,covered:!1},{top:.7,bottom:.965,inset:.17,portRow:.8,covered:!0}],Ot={yaw:.12,pitch:-.04,antenna:{yaw:.35,pitch:.5,length:.095}},et=16;function R(t,n,o,e,r,c){let a=(i,d)=>[n.origin[0]+n.u[0]*i+n.v[0]*d+n.normal[0]*f,n.origin[1]+n.u[1]*i+n.v[1]*d+n.normal[1]*f,n.origin[2]+n.u[2]*i+n.v[2]*d+n.normal[2]*f];t.quad([a(o,r),a(e,r),a(e,c),a(o,c)],n.normal,ct)}function Y(t,n,o,e,r){R(t,n,r,o-r,r,r+.0016),R(t,n,r,o-r,e-r-.0016,e-r),R(t,n,r,r+.0016,r,e-r),R(t,n,o-r-.0016,o-r,r,e-r)}function dt(t,n,o,e,r,c,a){t.quad([[n,o,c],[e,o,c],[e,r,c],[n,r,c]],[0,0,1],a)}function Nt(t){for(let n of[.018,.047])for(let o=0;o<30;o+=1){let e=.014+o*.0053;R(t,Vt,n-.0042,n+.0042,e,e+.0022)}for(let[n,o]of ut){let e=(o-n)*l.h/7;for(let r=0;r<7;r+=1){let c=n*l.h+r*e;R(t,Lt,.008,v.w-.004,c,c+e*.5),R(t,_t,v.d+.004,l.d-.012,c,c+e*.5)}}}function lt(t){return{low:l.h*(1-t.bottom)+.003,high:l.h*(1-t.top)-.003}}function Ct(t,n,o){let e=O,r=l.w-O,c=P;t.quad([[e,n,c-f],[r,n,c-f],[r,o,c-f],[e,o,c-f]],[0,0,-1],V),t.quad([[e,n+f,0],[r,n+f,0],[r,n+f,c],[e,n+f,c]],[0,1,0],V),t.quad([[e,o-f,0],[r,o-f,0],[r,o-f,c],[e,o-f,c]],[0,-1,0],V),t.quad([[e+f,n,0],[e+f,o,0],[e+f,o,c],[e+f,n,c]],[1,0,0],V),t.quad([[r-f,n,0],[r-f,o,0],[r-f,o,c],[r-f,n,c]],[-1,0,0],V);for(let i=0;i<6;i+=1){let d=e+.006+i*.0118,s=n+2*f;t.quad([[d,s,.003],[d+.0045,s,.003],[d+.0045,s,c-.003],[d,s,c-.003]],[0,1,0],at)}let a=n+.006;t.box(.015,a,.003,.071,a+.0016,c,Ft),t.box(.02,a+.0016,.004,.066,a+.0116,.0075,B)}function zt(t){let n=O,o=l.w-O;t.box(0,0,0,n,l.h,P,E),t.box(o,0,0,l.w,l.h,P,E);let e=0;for(let r of[...q].reverse()){let{low:c,high:a}=lt(r);t.box(n,e,0,o,c,P,E),Ct(t,c,a),e=a}t.box(n,e,0,o,l.h,P,E)}function Dt(t){for(let[n,o]of ut){let e=(o-n)*l.h/7;for(let r=0;r<7;r+=1){let c=n*l.h+r*e;R(t,tt,.02,.078,c,c+e*.5)}}R(t,tt,.098,.116,.006,l.h-.006);for(let n of q){let{low:o,high:e}=lt(n),r=(o+e)/2;t.box(l.w,r-.0025,.096,l.w+.002,r+.0025,.118,E)}}function Wt(t){Y(t,nt,v.w,v.h,.006);for(let n of[.019,.038])for(let o=0;o<14;o+=1){let e=.02+o*.0105;R(t,nt,n-.006,n+.006,e,e+.0035)}}function Ht(t){t.box(0,0,-.0012,l.w+.0012,ot,l.d+.0012,X),t.box(-v.w-.0012,0,-.0012,0,ot,v.d+.0012,X)}function U(t,n,o,e,r,c){let a=l.d+st;t.box(n-e/2,o-r/2,a,n+e/2,o+r/2,a+.002,it);let i=.0016,d=(r-i*(c+1))/c;for(let s=0;s<c;s+=1){let u=o+r/2-i-s*(d+i);dt(t,n-e/2+i,u-d,n+e/2-i,u,a+.002+f,at)}}function Gt(t,n){let o=Ot,e=G(n,o.yaw,o.pitch),r=.012,c=.034;t.orientedBox(e,[0,0,r/2],[.012,.0045,r],it),t.orientedBox(e,[0,0,r+c/2],[.018,.008,c],B);let a=F(e,[0,0,r+c]),i=F(e,[0,0,r+c+.006]);t.tube(a,i,.0042,B,et,!1,!0);let d=G(i,o.antenna.yaw,o.antenna.pitch);t.tube(i,F(d,[0,0,o.antenna.length]),.0036,B,et,!0,!0)}function Ut(t){let n=l.d,o=n+st;for(let e of q){let r=l.w*e.inset,c=l.w*.97,a=l.h*(1-e.top),i=l.h*(1-e.bottom),d=c-r,s=a-i;dt(t,r-.0016,i-.0016,c+.0016,a+.0016,n+f,ct),t.box(r,i,n,c,a,o,E);let u=a-s*e.portRow,b=x=>r+d*x;U(t,b(.245),u,.016,.0135,1),U(t,b(.573),u,.0135,.0155,2),U(t,b(.844),u,.0135,.0155,2);let h=e.covered?-.0039:.0039;Gt(t,[b(.844),u+h,o+.002]),e.covered&&t.box(r-.002,a-s*.58,o,c+.002,a+.001,o+.006,X);let p=a-s*.19-.0022,y=r+d*.2,m=r+d*.96,A=e.covered?.011:.008;t.box(y,p,o+A-.0045,m,p+.0045,o+A,E),t.box(y,p,o,y+.004,p+.0045,o+A,E),t.box(m-.004,p,o,m,p+.0045,o+A,E)}}function rt(t,n){let o=[...t];for(let e=0;e<n;e+=1){let r=o.slice(0,1);for(let c=0;c<o.length-1;c+=1){let a=o[c],i=o[c+1];!a||!i||r.push([a[0]*.75+i[0]*.25,a[1]*.75+i[1]*.25,a[2]*.75+i[2]*.25],[a[0]*.25+i[0]*.75,a[1]*.25+i[1]*.75,a[2]*.25+i[2]*.75])}r.push(...o.slice(-1)),o=r}return o}function Xt(t){let n=o=>[[-.05+o,.06,.003],[-.05+o,.058,-.012],[-.052+o,.03,-.02],[-.05+o,.0016,-.03],[-.06+o,.0016,-.07]];t.polyline(rt(n(0),3),.0015,Pt,10),t.polyline(rt(n(.0042),3),.0015,Mt,10)}function pt(){let t=new I;return t.box(0,0,P,l.w,l.h,l.d,E),t.box(-v.w,0,0,0,v.h,v.d,E),zt(t),Nt(t),Dt(t),Wt(t),Y(t,It,l.w,l.d,.005),Y(t,Bt,v.w,v.d,.005),Ht(t),Ut(t),Xt(t),t.pack()}var L={yaw:-.94,pitch:.22,dist:.5},Yt=.02,jt=.28,qt=1.5,Kt=.2,Zt=1.2,ft=.007,$t=14,mt={angle:1e-4,dist:1e-5};function Jt(t,n,o,e){let r=1/t,c=1/(o-e),a=new Float32Array(16);return a[0]=r/n,a[5]=r,a[10]=(e+o)*c,a[11]=-1,a[14]=2*e*o*c,a}function Qt(t,n){let o=t[0]-n[0],e=t[1]-n[1],r=t[2]-n[2],c=Math.hypot(o,e,r)||1,a=o/c,i=e/c,d=r/c,s=Math.hypot(d,a)||1,u=d/s,b=-a/s,h=i*b,p=d*u-a*b,y=-i*u,m=new Float32Array(16);return m[0]=u,m[1]=h,m[2]=a,m[5]=p,m[6]=i,m[8]=b,m[9]=y,m[10]=d,m[12]=-(u*t[0]+b*t[2]),m[13]=-(h*t[0]+p*t[1]+y*t[2]),m[14]=-(a*t[0]+i*t[1]+d*t[2]),m[15]=1,m}function tn(t,n){let o=new Float32Array(16);for(let e=0;e<4;e+=1)for(let r=0;r<4;r+=1)o[e*4+r]=(t[r]??0)*(n[e*4]??0)+(t[4+r]??0)*(n[e*4+1]??0)+(t[8+r]??0)*(n[e*4+2]??0)+(t[12+r]??0)*(n[e*4+3]??0);return o}var N=class{constructor(){this.target={...L};this.shown={...L};this.spinning=!0}get distance(){return this.target.dist}rotate(n,o){this.spinning=!1,this.target.yaw-=n*ft,this.target.pitch=Math.min(qt,Math.max(Yt,this.target.pitch-o*ft))}setDistance(n){this.spinning=!1,this.target.dist=Math.min(Zt,Math.max(Kt,n))}zoomBy(n){this.setDistance(this.target.dist*n)}reset(){this.spinning=!1,Object.assign(this.target,L),this.target.yaw=L.yaw+Math.round((this.shown.yaw-L.yaw)/(2*Math.PI))*2*Math.PI}step(n,o){this.spinning&&!o&&(this.target.yaw+=jt*n);let e=o?1:1-Math.exp(-n*$t),r=this.spinning&&!o;for(let c of["yaw","pitch","dist"]){let a=this.target[c]-this.shown[c],i=c==="dist"?mt.dist:mt.angle;if(Math.abs(a)<i){this.shown[c]=this.target[c];continue}this.shown[c]+=a*e,r=!0}return r}frame(n){let{yaw:o,pitch:e,dist:r}=this.shown,c=Math.cos(e),a=[S[0]+r*c*Math.sin(o),S[1]+r*Math.sin(e),S[2]+r*c*Math.cos(o)],i=.38*Math.max(1,.8/n);return{viewProj:tn(Jt(i,n,.05,20),Qt(a,S)),eye:a}}};var C=[.039,.039,.039],on=1.5,K=4,vt=`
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
`,rn=`${vt}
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
`,cn=`
attribute vec2 aXZ;
uniform mat4 uViewProj;
varying vec2 vXZ;
void main() {
  vXZ = aXZ;
  gl_Position = uViewProj * vec4(aXZ.x, 0.0, aXZ.y, 1.0);
}
`,an=`${vt}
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
`;function bt(t,n,o){let e=t.createShader(n);if(!e)throw new Error("shader");if(t.shaderSource(e,o),t.compileShader(e),!t.getShaderParameter(e,t.COMPILE_STATUS))throw t.deleteShader(e),new Error("shader");return e}function ht(t,n,o,e){let r=t.createProgram();if(!r)throw new Error("program");t.attachShader(r,bt(t,t.VERTEX_SHADER,n)),t.attachShader(r,bt(t,t.FRAGMENT_SHADER,o));for(let[c,a]of e.entries())t.bindAttribLocation(r,c,a);if(t.linkProgram(r),!t.getProgramParameter(r,t.LINK_STATUS))throw t.deleteProgram(r),new Error("program");return r}function Z(t,n,o){let e=t.createBuffer();return t.bindBuffer(n,e),t.bufferData(n,o,t.STATIC_DRAW),e}function yt(t){let n=ht(t,en,rn,["aPos","aNrm","aSurf"]),o=ht(t,cn,an,["aXZ"]),e=pt(),r=Z(t,t.ARRAY_BUFFER,e.data),c=Z(t,t.ELEMENT_ARRAY_BUFFER,e.indices),a=on,i=Z(t,t.ARRAY_BUFFER,new Float32Array([-a,-a,a,-a,-a,a,a,a])),d=t.getUniformLocation(n,"uViewProj"),s=t.getUniformLocation(n,"uEye"),u=t.getUniformLocation(o,"uViewProj");return t.useProgram(o),t.uniform4fv(t.getUniformLocation(o,"uTower"),j.tower),t.uniform4fv(t.getUniformLocation(o,"uWing"),j.wing),t.uniform2f(t.getUniformLocation(o,"uCenter"),S[0],S[2]),t.uniform3fv(t.getUniformLocation(o,"uBackground"),C),t.enable(t.DEPTH_TEST),t.clearColor(C[0],C[1],C[2],1),t.enableVertexAttribArray(0),{draw(b,h){t.clear(t.COLOR_BUFFER_BIT|t.DEPTH_BUFFER_BIT),t.useProgram(o),t.uniformMatrix4fv(u,!1,b),t.bindBuffer(t.ARRAY_BUFFER,i),t.vertexAttribPointer(0,2,t.FLOAT,!1,0,0),t.drawArrays(t.TRIANGLE_STRIP,0,4),t.enableVertexAttribArray(1),t.enableVertexAttribArray(2),t.useProgram(n),t.uniformMatrix4fv(d,!1,b),t.uniform3fv(s,h),t.bindBuffer(t.ARRAY_BUFFER,r);let p=10*K;t.vertexAttribPointer(0,3,t.FLOAT,!1,p,0),t.vertexAttribPointer(1,3,t.FLOAT,!1,p,3*K),t.vertexAttribPointer(2,4,t.FLOAT,!1,p,6*K),t.bindBuffer(t.ELEMENT_ARRAY_BUFFER,c),t.drawElements(t.TRIANGLES,e.indices.length,t.UNSIGNED_SHORT,0),t.disableVertexAttribArray(1),t.disableVertexAttribArray(2)}}}var xt=`.rack-view {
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
`;var un=.0011,dn=.05,ln=2,_=null,$=null;function g(t,n,o){let e=document.createElement(t);return n&&(e.className=n),o!=null&&(e.textContent=o),e}function pn(){if(document.getElementById("rackStyle"))return;let t=document.createElement("style");t.id="rackStyle",t.textContent=xt,document.head.appendChild(t)}function Et(t){let n=t.canvas.getContext("webgl",{alpha:!1,antialias:!0,depth:!0,stencil:!1,powerPreference:"low-power"});try{t.scene=n?yt(n):null}catch{t.scene=null}t.fallback.hidden=t.scene!==null}function fn(t){let n=t.canvas.getContext("webgl"),o=t.scene;if(!n||!o||n.isContextLost())return;let e=t.canvas.clientWidth,r=t.canvas.clientHeight;if(e<2||r<2)return;let c=Math.min(window.devicePixelRatio||1,ln),a=Math.floor(e*c),i=Math.floor(r*c);(t.canvas.width!==a||t.canvas.height!==i)&&(t.canvas.width=a,t.canvas.height=i),n.viewport(0,0,a,i);let{viewProj:d,eye:s}=t.orbit.frame(e/r);o.draw(d,s)}function gt(t,n){if(t.raf=0,!t.open||document.hidden)return;let o=Math.min((n-t.lastFrame)/1e3,dn);t.lastFrame=n;let e=window.matchMedia("(prefers-reduced-motion: reduce)").matches,r=t.orbit.step(o,e);fn(t),r&&(t.raf=requestAnimationFrame(c=>gt(t,c)))}function w(t){t.raf||!t.open||document.hidden||(t.lastFrame=performance.now(),t.raf=requestAnimationFrame(n=>gt(t,n)))}function At(t){let[n,o]=[...t.values()];return!n||!o?null:Math.hypot(n.x-o.x,n.y-o.y)}function mn(t,n){t.canvas.setPointerCapture(n.pointerId),t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let o=At(t.pointers);o&&(t.pinch={span:o,dist:t.orbit.distance})}function bn(t,n){let o=t.pointers.get(n.pointerId);if(!o)return;t.pointers.set(n.pointerId,{x:n.clientX,y:n.clientY});let e=At(t.pointers);t.pinch&&e?t.orbit.setDistance(t.pinch.dist*(t.pinch.span/e)):t.orbit.rotate(n.clientX-o.x,n.clientY-o.y),w(t)}function Rt(t,n){t.pointers.delete(n.pointerId),t.pointers.size<2&&(t.pinch=null),t.canvas.hasPointerCapture(n.pointerId)&&t.canvas.releasePointerCapture(n.pointerId)}function hn(t,n){n.preventDefault();let o=n.deltaMode===1?16:n.deltaMode===2?window.innerHeight:1;t.orbit.zoomBy(Math.exp(n.deltaY*o*un)),w(t)}function kt(t){t.key!=="Escape"||!_?.open||(t.preventDefault(),t.stopPropagation(),J())}function St(t){let n=document.querySelector(".app");n instanceof HTMLElement&&(n.inert=t)}function wt(t){let n=document.getElementById("rackLink");n&&n.setAttribute("aria-expanded",t?"true":"false")}function vn(){pn();let t=g("div","rack-view");t.id="rackView",t.hidden=!0,t.setAttribute("role","dialog"),t.setAttribute("aria-modal","true"),t.setAttribute("aria-label","Raspberry Pi Rack");let n=g("canvas");n.width=2,n.height=2;let o=g("p","rack-fallback","WebGL is unavailable in this browser, so the rack cannot be shown.");o.hidden=!0;let e=g("div","rack-bar"),r=g("p","rack-title","Raspberry Pi Rack"),c=g("div","rack-actions"),a=g("button","rack-btn","Reset view");a.type="button";let i=g("button","rack-btn rack-close","\xD7");i.type="button",i.setAttribute("aria-label","Close rack"),c.append(a,i),e.append(r,c);let d=g("p","rack-hint","Drag to orbit \xB7 scroll or pinch to zoom");t.append(n,o,e,d),document.body.append(t);let s={root:t,canvas:n,fallback:o,closeBtn:i,scene:null,orbit:new N,open:!1,raf:0,lastFrame:0,pointers:new Map,pinch:null};return n.addEventListener("pointerdown",u=>mn(s,u)),n.addEventListener("pointermove",u=>bn(s,u)),n.addEventListener("pointerup",u=>Rt(s,u)),n.addEventListener("pointercancel",u=>Rt(s,u)),n.addEventListener("wheel",u=>hn(s,u),{passive:!1}),n.addEventListener("webglcontextlost",u=>{u.preventDefault(),s.scene=null,s.fallback.hidden=!1}),n.addEventListener("webglcontextrestored",()=>{Et(s),w(s)}),a.addEventListener("click",()=>{s.orbit.reset(),w(s)}),i.addEventListener("click",()=>J()),new ResizeObserver(()=>w(s)).observe(t),document.addEventListener("visibilitychange",()=>w(s)),Et(s),s}function yn(){let t=_??vn();_=t,!t.open&&($=document.activeElement instanceof HTMLElement?document.activeElement:null,t.open=!0,t.root.hidden=!1,St(!0),wt(!0),document.addEventListener("keydown",kt,!0),t.closeBtn.focus(),w(t))}function J(){let t=_;if(!t?.open)return;t.open=!1,t.raf&&cancelAnimationFrame(t.raf),t.raf=0,t.pointers.clear(),t.pinch=null,t.root.hidden=!0,document.removeEventListener("keydown",kt,!0),St(!1),wt(!1);let n=$??document.getElementById("rackLink");$=null,n instanceof HTMLElement&&n.focus()}function Vn(){_?.open?J():yn()}export{Vn as toggleRack};
