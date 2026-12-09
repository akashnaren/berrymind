var U=`.rack-view {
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
`;function H(n,t){return[n[1]*t[2]-n[2]*t[1],n[2]*t[0]-n[0]*t[2],n[0]*t[1]-n[1]*t[0]]}function A(n){let t=Math.hypot(n[0],n[1],n[2])||1;return[n[0]/t,n[1]/t,n[2]/t]}function N(n,t,o){let e=Math.cos(o),a=Math.sin(o),r=Math.cos(t),i=Math.sin(t),c=A([i*e,a,r*e]),l=A([r,0,-i]),s=A(H(c,l));return{origin:n,x:l,y:s,z:c}}function C(n,t){return[n.origin[0]+t[0]*n.x[0]+t[1]*n.y[0]+t[2]*n.z[0],n.origin[1]+t[0]*n.x[1]+t[1]*n.y[1]+t[2]*n.z[1],n.origin[2]+t[0]*n.x[2]+t[1]*n.y[2]+t[2]*n.z[2]]}var cn={origin:[0,0,0],x:[1,0,0],y:[0,1,0],z:[0,0,1]},V=class{constructor(){this.pos=[];this.nrm=[];this.col=[];this.idx=[]}box(t,o,e,a,r,i,c){this.orientedBox(cn,[(t+a)/2,(o+r)/2,(e+i)/2],[Math.abs(a-t),Math.abs(r-o),Math.abs(i-e)],c)}orientedBox(t,o,e,a){let r=e[0]/2,i=e[1]/2,c=e[2]/2,l=[{n:[0,0,1],corners:[[-r,-i,c],[r,-i,c],[r,i,c],[-r,i,c]]},{n:[0,0,-1],corners:[[r,-i,-c],[-r,-i,-c],[-r,i,-c],[r,i,-c]]},{n:[1,0,0],corners:[[r,-i,c],[r,-i,-c],[r,i,-c],[r,i,c]]},{n:[-1,0,0],corners:[[-r,-i,-c],[-r,-i,c],[-r,i,c],[-r,i,-c]]},{n:[0,1,0],corners:[[-r,i,c],[r,i,c],[r,i,-c],[-r,i,-c]]},{n:[0,-1,0],corners:[[-r,-i,-c],[r,-i,-c],[r,-i,c],[-r,-i,c]]}];for(let s of l){let d=A([s.n[0]*t.x[0]+s.n[1]*t.y[0]+s.n[2]*t.z[0],s.n[0]*t.x[1]+s.n[1]*t.y[1]+s.n[2]*t.z[1],s.n[0]*t.x[2]+s.n[1]*t.y[2]+s.n[2]*t.z[2]]),u=this.pos.length/3;for(let p of s.corners){let m=C(t,[o[0]+p[0],o[1]+p[1],o[2]+p[2]]);this.pos.push(m[0],m[1],m[2]),this.nrm.push(d[0],d[1],d[2]),this.col.push(a[0],a[1],a[2])}this.idx.push(u,u+1,u+2,u,u+2,u+3)}}tube(t,o,e,a,r,i,c){let l=[o[0]-t[0],o[1]-t[1],o[2]-t[2]];if(Math.hypot(l[0],l[1],l[2])<1e-6)return;let d=A(l),u=Math.abs(d[1])<.85?[0,1,0]:[1,0,0],p=A(H(u,d)),m=A(H(d,p)),P=y=>{let M=this.pos.length/3;for(let h=0;h<r;h+=1){let W=h/r*Math.PI*2,D=Math.cos(W),I=Math.sin(W),z=A([p[0]*D+m[0]*I,p[1]*D+m[1]*I,p[2]*D+m[2]*I]);this.pos.push(y[0]+z[0]*e,y[1]+z[1]*e,y[2]+z[2]*e),this.nrm.push(z[0],z[1],z[2]),this.col.push(a[0],a[1],a[2])}return M},R=P(t),w=P(o);for(let y=0;y<r;y+=1){let M=(y+1)%r;this.idx.push(R+y,R+M,w+M,R+y,w+M,w+y)}i&&this.cap(t,p,m,[-d[0],-d[1],-d[2]],e,a,r),c&&this.cap(o,p,m,d,e,a,r)}polyline(t,o,e,a=8){for(let r=0;r<t.length-1;r+=1){let i=t[r],c=t[r+1];!i||!c||this.tube(i,c,o,e,a,r===0,r===t.length-2)}}pack(){if(this.pos.length/3>65535)throw new Error("rack mesh is too large");let t=new Float32Array(this.pos.length*3),o=this.pos.length/3;for(let e=0;e<o;e+=1){let a=e*9;t[a]=this.pos[e*3]??0,t[a+1]=this.pos[e*3+1]??0,t[a+2]=this.pos[e*3+2]??0,t[a+3]=this.nrm[e*3]??0,t[a+4]=this.nrm[e*3+1]??0,t[a+5]=this.nrm[e*3+2]??0,t[a+6]=this.col[e*3]??0,t[a+7]=this.col[e*3+1]??0,t[a+8]=this.col[e*3+2]??0}return{data:t,indices:Uint16Array.from(this.idx)}}cap(t,o,e,a,r,i,c){let l=this.pos.length/3;this.pos.push(t[0],t[1],t[2]),this.nrm.push(a[0],a[1],a[2]),this.col.push(i[0],i[1],i[2]);for(let s=0;s<c;s+=1){let d=s/c*Math.PI*2,u=Math.cos(d),p=Math.sin(d);this.pos.push(t[0]+(o[0]*u+e[0]*p)*r,t[1]+(o[1]*u+e[1]*p)*r,t[2]+(o[2]*u+e[2]*p)*r),this.nrm.push(a[0],a[1],a[2]),this.col.push(i[0],i[1],i[2])}for(let s=0;s<c;s+=1)this.idx.push(l,l+1+s,l+1+(s+1)%c)}};var x=[.42,.47,.53],_=[.16,.18,.2],sn=[.12,.14,.16],j=[.1,.36,.18],q=[.74,.76,.78],un=[.06,.06,.065],ln=[.08,.08,.085],dn=[.2,.85,.32],K=[.05,.05,.055],pn=[.62,.12,.11],bn=[.1,.11,.12],hn=[.91,.89,.85],fn=[.89,.88,.85],mn=[.33,.35,.38],g=0,b=.094,v=.002,k=.138,S=0,f=.08;function xn(n){switch(n){case"top":return{yaw:.28,pitch:.16,length:.034,antenna:.04,antennaYaw:.45,antennaPitch:.4,led:!0};case"mid":return{yaw:.48,pitch:-.04,length:.032,antenna:.062,antennaYaw:.62,antennaPitch:.12,led:!1};case"low":return{yaw:.78,pitch:-.22,length:.03,antenna:.07,antennaYaw:.95,antennaPitch:-.04,led:!1};default:return n}}function yn(n,t,o,e){n.box(t,o-.0065,e,t+.015,o+.0065,e+.011,q),n.box(t+.0022,o-.0042,e+.007,t+.0128,o+.0042,e+.0135,_)}function X(n,t,o,e){n.box(t,o-.0048,e,t+.013,o+.0048,e+.009,q),n.box(t+.0016,o-.003,e+.005,t+.0114,o+.003,e+.011,_)}function gn(n,t,o,e,a){let r=N(t,o,e),i=C(r,[0,0,a]);n.polyline([t,i],.0017,ln,6)}function vn(n,t,o){let e=xn(o),a=N(t,e.yaw,e.pitch);n.orientedBox(a,[0,0,e.length/2],[.013,.0055,e.length],un),e.led&&n.orientedBox(a,[.004,.0022,e.length*.62],[.0022,.0022,.0022],dn);let r=C(a,[0,.002,e.length*.92]);gn(n,r,e.antennaYaw,e.antennaPitch,e.antenna)}function kn(n,t,o,e){let a=f-.03;n.box(g+.006,t+.001,a,b-.006,o-.001,f-.017,_),n.box(g+.014,t+.01,a-.002,b-.02,o-.012,a,j);let r=(t+o)/2-.001,i=f-.017;yn(n,.016,r,i),X(n,.036,r,i),X(n,.054,r,i),n.box(.038,o-.001,f-.005,.056,o+.003,f+.005,x),vn(n,[.06,r,f-.008],e)}function En(n){n.box(g,v,S,b,k,S+.005,x),n.box(g,v,S,g+.005,k,f,x),n.box(b-.005,v,S,b,k,f,x),n.box(g,v,S,b,v+.005,f,x);let t=[[.012,.046,"low"],[.054,.088,"mid"],[.096,.13,"top"]];n.box(g,v,f-.005,b,t[0]?.[0]??v,f,x),n.box(g,t[0]?.[1]??v,f-.005,b,t[1]?.[0]??v,f,x),n.box(g,t[1]?.[1]??v,f-.005,b,t[2]?.[0]??v,f,x),n.box(g,t[2]?.[1]??v,f-.005,b,k,f,x);for(let o of t){let e=o[0],a=o[1],r=o[2];kn(n,e,a,r)}}function Rn(n){n.box(-.032+.006,.008,.006,-.004,.128,.074,sn),n.box(-.004-.004,.008,.006,-.004,.128,.074,x),n.box(-.032,.008,.006,-.032+.004,.128,.006+.007,x),n.box(-.032,.008,.074-.007,-.032+.004,.128,.074,x),n.box(-.032,.008,.006,-.004,.008+.005,.074,x),n.box(-.032,.128-.005,.006,-.004,.128,.074,x);let c=[{y:.09,rows:5},{y:.052,rows:5},{y:.018,rows:4}];for(let l of c)for(let s=0;s<l.rows;s+=1){let d=l.y+s*.0048;n.box(-.032,d,.006+.012,-.032+.004,d+.0023,.074-.012,x)}}function Mn(n){n.box(g,k-.004,.024,b,k+.006,f,x),n.box(g+.01,k-.006,.004,b-.012,k-.001,.026,j);for(let t=0;t<6;t+=1){let o=.006+t*.003;n.box(g+.026,k-.001,o,b-.03,k+.014,o+.0015,bn)}}function An(n){n.polyline([[b-.002,.104,.012],[b+.03,.09,.004],[b+.07,.04,.02],[b+.1,.008,.05]],.0024,K,6),n.polyline([[b-.002,.072,.018],[b+.028,.05,.008],[b+.06,.012,.03]],.002,K,6),n.polyline([[-.02,.05,.006],[-.048,.02,-.004],[-.07,.004,.012]],.0016,pn,5)}function Ln(n){n.box(-.46,-.02,-.12,.7,0,.55,hn),n.box(-.55,.001,-.16,.9,.78,-.05,fn),n.box(.42,0,-.04,.58,.34,.02,mn)}function Z(){let n=new V;return Ln(n),En(n),Rn(n),Mn(n),An(n),n.pack()}var T={yaw:-.58,pitch:.3,dist:.42},B=[.012,.07,.04],Pn=[.28,.86,.42],G=[.89,.88,.85],wn=`
attribute vec3 aPos;
attribute vec3 aNrm;
attribute vec3 aCol;
uniform mat4 uViewProj;
varying vec3 vNrm;
varying vec3 vCol;
varying vec3 vWorld;
void main() {
  vWorld = aPos;
  vNrm = aNrm;
  vCol = aCol;
  gl_Position = uViewProj * vec4(aPos, 1.0);
}
`,zn=`
precision mediump float;
varying vec3 vNrm;
varying vec3 vCol;
varying vec3 vWorld;
uniform vec3 uLight;
uniform vec3 uEye;
void main() {
  vec3 n = normalize(vNrm);
  vec3 l = normalize(uLight);
  float ndl = dot(n, l);
  float wrap = clamp(ndl * 0.45 + 0.55, 0.0, 1.0);
  float diff = clamp(ndl, 0.0, 1.0);
  vec3 viewDir = normalize(uEye - vWorld);
  float spec = pow(clamp(dot(n, normalize(l + viewDir)), 0.0, 1.0), 28.0);
  vec3 color = vCol * (vec3(0.20, 0.21, 0.23) + wrap * 0.64) + vCol * diff * 0.16 + vec3(spec * 0.07);
  gl_FragColor = vec4(color, 1.0);
}
`,F=null,Y=null;function E(n,t,o){let e=document.createElement(n);return t&&(e.className=t),o!=null&&(e.textContent=o),e}function Tn(){if(document.getElementById("rackStyle"))return;let n=document.createElement("style");n.id="rackStyle",n.textContent=U,document.head.appendChild(n)}function J(n,t,o){let e=n.createShader(t);if(!e)throw new Error("shader");if(n.shaderSource(e,o),n.compileShader(e),!n.getShaderParameter(e,n.COMPILE_STATUS))throw n.deleteShader(e),new Error("shader");return e}function Sn(n){let t=n.createProgram();if(!t)throw new Error("program");if(n.attachShader(t,J(n,n.VERTEX_SHADER,wn)),n.attachShader(t,J(n,n.FRAGMENT_SHADER,zn)),n.bindAttribLocation(t,0,"aPos"),n.bindAttribLocation(t,1,"aNrm"),n.bindAttribLocation(t,2,"aCol"),n.linkProgram(t),!n.getProgramParameter(t,n.LINK_STATUS))throw n.deleteProgram(t),new Error("program");return t}function Fn(n,t){let o=Z(),e=n.createBuffer();n.bindBuffer(n.ARRAY_BUFFER,e),n.bufferData(n.ARRAY_BUFFER,o.data,n.STATIC_DRAW);let a=36;n.enableVertexAttribArray(0),n.vertexAttribPointer(0,3,n.FLOAT,!1,a,0),n.enableVertexAttribArray(1),n.vertexAttribPointer(1,3,n.FLOAT,!1,a,12),n.enableVertexAttribArray(2),n.vertexAttribPointer(2,3,n.FLOAT,!1,a,24);let r=n.createBuffer();n.bindBuffer(n.ELEMENT_ARRAY_BUFFER,r),n.bufferData(n.ELEMENT_ARRAY_BUFFER,o.indices,n.STATIC_DRAW);let i=n.getUniformLocation(t,"uLight");return n.useProgram(t),n.uniform3fv(i,Pn),o.indices.length}function Q(n){let t=n.canvas.getContext("webgl",{alpha:!1,antialias:!0,depth:!0,stencil:!1,powerPreference:"low-power"});if(!t){n.gl=null,n.fallback.hidden=!1;return}try{let o=Sn(t);n.program=o,n.indexCount=Fn(t,o),n.gl=t,n.fallback.hidden=!0,t.enable(t.DEPTH_TEST),t.clearColor(G[0],G[1],G[2],1)}catch{n.gl=null,n.fallback.hidden=!1}}function Vn(n,t,o,e){let a=1/Math.tan(n/2),r=1/(o-e),i=new Float32Array(16);return i[0]=a/t,i[5]=a,i[10]=(e+o)*r,i[11]=-1,i[14]=2*e*o*r,i}function Cn(n,t){let o=n[0]-t[0],e=n[1]-t[1],a=n[2]-t[2],r=Math.hypot(o,e,a)||1,i=o/r,c=e/r,l=a/r,s=l,d=0,u=-i,p=Math.hypot(s,d,u)||1,m=s/p,P=d/p,R=u/p,w=c*R-l*P,y=l*m-i*R,M=i*P-c*m,h=new Float32Array(16);return h[0]=m,h[1]=w,h[2]=i,h[4]=P,h[5]=y,h[6]=c,h[8]=R,h[9]=M,h[10]=l,h[12]=-(m*n[0]+P*n[1]+R*n[2]),h[13]=-(w*n[0]+y*n[1]+M*n[2]),h[14]=-(i*n[0]+c*n[1]+l*n[2]),h[15]=1,h}function Bn(n,t){let o=new Float32Array(16);for(let e=0;e<4;e+=1)for(let a=0;a<4;a+=1)o[e*4+a]=(n[a]??0)*(t[e*4]??0)+(n[4+a]??0)*(t[e*4+1]??0)+(n[8+a]??0)*(t[e*4+2]??0)+(n[12+a]??0)*(t[e*4+3]??0);return o}function Dn(n){let t=Math.cos(n.pitch);return[B[0]+n.dist*t*Math.sin(n.yaw),B[1]+n.dist*Math.sin(n.pitch),B[2]+n.dist*t*Math.cos(n.yaw)]}function In(n){let t=n.gl,o=n.program;if(!n.open||!t||!o||document.hidden||t.isContextLost())return;let e=n.canvas.clientWidth,a=n.canvas.clientHeight;if(e<2||a<2)return;let r=Math.min(window.devicePixelRatio||1,2),i=Math.floor(e*r),c=Math.floor(a*r);(n.canvas.width!==i||n.canvas.height!==c)&&(n.canvas.width=i,n.canvas.height=c),t.viewport(0,0,i,c),t.clear(t.COLOR_BUFFER_BIT|t.DEPTH_BUFFER_BIT);let l=Dn(n),s=e/a,d=2*Math.atan(Math.tan(.39)/Math.max(s,.2)),u=Bn(Vn(d,s,.02,20),Cn(l,B));t.useProgram(o);let p=t.getUniformLocation(o,"uViewProj"),m=t.getUniformLocation(o,"uEye");t.uniformMatrix4fv(p,!1,u),t.uniform3fv(m,l),t.drawElements(t.TRIANGLES,n.indexCount,t.UNSIGNED_SHORT,0)}function L(n){n.raf||!n.open||document.hidden||(n.raf=requestAnimationFrame(()=>{n.raf=0,In(n)}))}function Hn(n){return Math.min(1.28,Math.max(-.25,n))}function nn(n){return Math.min(1.7,Math.max(.18,n))}function tn(n){if(n.size<2)return null;let t=[...n.values()],o=t[0],e=t[1];return!o||!e?null:Math.hypot(o.x-e.x,o.y-e.y)}function Nn(n,t){n.canvas.setPointerCapture(t.pointerId),n.pointers.set(t.pointerId,{x:t.clientX,y:t.clientY});let o=tn(n.pointers);n.pointers.size>=2&&o&&(n.pinch={span:o,dist:n.dist})}function _n(n,t){let o=n.pointers.get(t.pointerId);if(!o)return;if(n.pointers.set(t.pointerId,{x:t.clientX,y:t.clientY}),n.pointers.size>=2&&n.pinch){let r=tn(n.pointers);r&&n.pinch.span>0&&(n.dist=nn(n.pinch.dist*(n.pinch.span/r))),L(n);return}let e=t.clientX-o.x,a=t.clientY-o.y;n.yaw-=e*.007,n.pitch=Hn(n.pitch-a*.007),L(n)}function $(n,t){n.pointers.delete(t.pointerId),n.pointers.size<2&&(n.pinch=null),n.canvas.hasPointerCapture(t.pointerId)&&n.canvas.releasePointerCapture(t.pointerId)}function Gn(n,t){t.preventDefault();let o=t.deltaMode===1?16:t.deltaMode===2?window.innerHeight:1;n.dist=nn(n.dist*Math.exp(t.deltaY*o*.0011)),L(n)}function en(n){n.key!=="Escape"||!F?.open||(n.preventDefault(),n.stopPropagation(),O())}function on(n){let t=document.querySelector(".app");t instanceof HTMLElement&&(t.inert=n)}function rn(n){let t=document.getElementById("rackLink");t instanceof HTMLButtonElement&&t.setAttribute("aria-expanded",n?"true":"false")}function Yn(){Tn();let n=E("div","rack-view");n.id="rackView",n.hidden=!0,n.setAttribute("role","dialog"),n.setAttribute("aria-modal","true"),n.setAttribute("aria-label","Raspberry Pi rack");let t=E("canvas");t.width=2,t.height=2;let o=E("p","rack-fallback","WebGL is unavailable in this browser, so the rack cannot be shown.");o.hidden=!0;let e=E("div","rack-bar"),a=E("p","rack-title","Raspberry Pi rack"),r=E("div","rack-actions"),i=E("button","rack-btn","Reset view");i.type="button";let c=E("button","rack-btn rack-close","\xD7");c.type="button",c.setAttribute("aria-label","Close rack"),r.append(i,c),e.append(a,r);let l=E("p","rack-hint","Drag to orbit \xB7 scroll or pinch to zoom");n.append(t,o,e,l),document.body.append(n);let s={root:n,canvas:t,fallback:o,closeBtn:c,gl:null,program:null,indexCount:0,yaw:T.yaw,pitch:T.pitch,dist:T.dist,open:!1,raf:0,pointers:new Map,pinch:null};return t.addEventListener("pointerdown",u=>Nn(s,u)),t.addEventListener("pointermove",u=>_n(s,u)),t.addEventListener("pointerup",u=>$(s,u)),t.addEventListener("pointercancel",u=>$(s,u)),t.addEventListener("wheel",u=>Gn(s,u),{passive:!1}),t.addEventListener("webglcontextlost",u=>{u.preventDefault(),s.gl=null,s.fallback.hidden=!1}),t.addEventListener("webglcontextrestored",()=>{Q(s),L(s)}),i.addEventListener("click",()=>{s.yaw=T.yaw,s.pitch=T.pitch,s.dist=T.dist,L(s)}),c.addEventListener("click",()=>O()),new ResizeObserver(()=>L(s)).observe(n),document.addEventListener("visibilitychange",()=>{document.hidden||L(s)}),Q(s),s}function On(){let n=F??Yn();F=n,!n.open&&(Y=document.activeElement instanceof HTMLElement?document.activeElement:null,n.open=!0,n.root.hidden=!1,on(!0),rn(!0),document.addEventListener("keydown",en,!0),n.closeBtn.focus(),L(n))}function O(){let n=F;if(!n?.open)return;n.open=!1,n.raf&&cancelAnimationFrame(n.raf),n.raf=0,n.pointers.clear(),n.pinch=null,n.root.hidden=!0,document.removeEventListener("keydown",en,!0),on(!1),rn(!1);let t=Y??document.getElementById("rackLink");Y=null,t instanceof HTMLElement&&t.focus()}function Zn(){F?.open?O():On()}export{Zn as toggleRack};
