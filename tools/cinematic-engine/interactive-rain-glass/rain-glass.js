/* OPSIS local wallpaper v1; optical preview, not a physical fluid solver. */
(()=>{'use strict';
const canvas=document.querySelector('#scene'),poster=document.querySelector('#poster');
const pointer=OpsisPointerMotion.create(),reduce=matchMedia('(prefers-reduced-motion: reduce)');
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
let gl,program,vao,buffer,texture,uniform={},ready=false,lost=false,hello=false,subscribed=false,raf=0,clock=0,last=0,fixed=null,strength=65,staticView=false,quality='Balanced',motion={x:.5,y:.5,weight:0};
const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec2 corner;
layout(location=1) in vec4 lens;
uniform vec2 size;
uniform bool background;
out vec2 uv;out vec2 local;flat out vec4 drop;
void main(){drop=lens;local=corner;vec2 p=background?(corner+1.)*.5:lens.xy+corner*lens.zw;uv=p;gl_Position=vec4(p.x*2.-1.,1.-p.y*2.,0.,1.);}`;
const fragment=`#version 300 es
precision highp float;
in vec2 uv;in vec2 local;flat in vec4 drop;
uniform sampler2D plate;uniform vec2 size;uniform vec3 cursor;uniform bool background;
out vec4 color;
float sq(float x){return x*x;}
void main(){if(background){color=vec4(texture(plate,clamp(uv,0.,1.)).rgb,1.);return;}
vec2 p=local;p.x*=1.+.16*clamp(-p.y,0.,1.);float rad=dot(p,p);if(rad>=1.)discard;
float cap=sqrt(max(1.-rad,0.));vec3 normal=normalize(vec3(p,-max(cap,.001)));
vec3 ray=refract(vec3(0.,0.,1.),normal,1./1.333);
vec2 d=(3.5*drop.z*ray.xy/max(ray.z,.15))*vec2(1.,size.x/size.y);
vec3 warped=texture(plate,clamp(uv+d,0.,1.)).rgb;
float rim=.0204+.9796*pow(1.-cap,5.);float h=exp(-sq((p.x+.42)/.24)-sq((p.y+.48)/.12));
float g=exp(-sq((p.x-.38)/.19)-sq((p.y-.43)/.16));
float shade=clamp(.87+.16*cap-.28*exp(-sq((p.y-.82)/.12)),.42,1.);
vec3 c=warped*shade*(1.-rim*.7)+rim*vec3(.49,.76,.92)*.72+h*vec3(1.,.91,.75)*.65+g*vec3(.18,.55,1.)*.35;
float nearby=cursor.z*exp(-dot((uv-cursor.xy)*vec2(size.x/size.y,1.),(uv-cursor.xy)*vec2(size.x/size.y,1.))*32.);
c+=nearby*(rim*.8+h*.45)*vec3(.55,.8,1.);float a=clamp((1.-sqrt(rad))*min(drop.z*size.x,drop.w*size.y),0.,1.);color=vec4(clamp(c,0.,1.),a);}`;
function compile(type,src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
function active(){return ready&&!lost&&!document.hidden&&!reduce.matches&&!staticView;}
function subscription(){const wanted=hello&&active()&&strength>0;if(wanted!==subscribed){subscribed=wanted;parent.postMessage({opsis:'subscribe',audio:false,gpu:false,pointer:wanted},'*');}if(!wanted)pointer.reset();}
function stop(){if(raf)cancelAnimationFrame(raf);raf=0;last=0;}
function sync(){subscription();if(!active()){stop();canvas.hidden=true;return;}canvas.hidden=false;if(fixed===null&&!raf)raf=requestAnimationFrame(tick);}
function resize(){const max=quality==='High'?1920:quality==='Eco'?640:1280;const scale=Math.min(devicePixelRatio,max/Math.max(1,innerWidth),(max*9/16)/Math.max(1,innerHeight));const w=Math.max(2,Math.round(innerWidth*scale)),h=Math.max(2,Math.round(innerHeight*scale));if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}gl.viewport(0,0,w,h);}
function draw(t,dt){if(!active())return;resize();motion=pointer.step(dt,strength);const w=canvas.width,h=canvas.height,values=[];
 for(const [x,b,r,k,drift,phi,bead] of OpsisRainGlassData){const q=((t%30+30)%30/30*k+b)%1;let y,s,a;if(bead){y=-.13+1.26*q*q*(3-2*q);s=.76+.24*Math.sin(Math.PI*q);a=1.05+.6*q*q;}else{y=-.13+1.26*q**1.38;s=.85+.15*Math.sin(Math.PI*q);a=1.35+.75*q;}
 let cx=x+drift*Math.sin(2*Math.PI*q+phi);const dx=(cx-motion.x)*w/h,dy=y-motion.y;const influence=motion.weight*Math.exp(-(dx*dx+dy*dy)*42);cx+=clamp(dx,-.15,.15)*influence*.12*h/w;y+=clamp(dy,-.15,.15)*influence*.10;values.push(cx,y,r*s*h/w,r*s*a);}
 gl.useProgram(program);gl.bindVertexArray(vao);gl.uniform2f(uniform.size,w,h);gl.uniform3f(uniform.cursor,motion.x,motion.y,motion.weight);gl.uniform1i(uniform.background,1);gl.disable(gl.BLEND);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferSubData(gl.ARRAY_BUFFER,0,new Float32Array(values));gl.uniform1i(uniform.background,0);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,OpsisRainGlassData.length);gl.disable(gl.BLEND);
}
function tick(now){raf=0;if(!active()||fixed!==null)return;const dt=last?Math.min(.1,(now-last)/1000):0;last=now;clock=(clock+dt)%30;draw(clock,dt);raf=requestAnimationFrame(tick);}
function props(p){if(!p||typeof p!=='object')return;if(Number.isFinite(p.pointerStrength))strength=100*clamp(p.pointerStrength,0,1);if(typeof p.staticView==='boolean')staticView=p.staticView;if(['Eco','Balanced','High'].includes(p.quality))quality=p.quality;sync();}
addEventListener('message',e=>{if(e.source!==parent||e.data?.opsis!==true)return;const m=e.data;if(m.type==='hello'&&m.version===1){hello=true;subscribed=false;sync();}else if(m.type==='pointer'&&subscribed)pointer.sample(m);else if(m.type==='props')props(m.values??m.props??{});});
reduce.addEventListener('change',sync);document.addEventListener('visibilitychange',sync);addEventListener('resize',()=>{if(fixed!==null)draw(fixed,0);});
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();lost=true;sync();});
canvas.addEventListener('webglcontextrestored',()=>{lost=true;sync();});
window.OpsisRainGlass={renderAt(t){if(!Number.isFinite(t))throw Error('invalid time');fixed=t;stop();draw(t,.1);return this.status();},resume(){fixed=null;sync();},status(){return {ready,active:active(),hidden:document.hidden,reducedMotion:reduce.matches,staticView,lost,subscribed,weight:motion.weight,rendering:!!raf,backend:ready&&!lost?'webgl2':'poster',width:canvas.width,height:canvas.height};}};
const img=new Image();img.onload=()=>{try{gl=canvas.getContext('webgl2',{alpha:false,antialias:false,preserveDrawingBuffer:false});if(!gl)throw Error('WebGL2 unavailable');program=gl.createProgram();gl.attachShader(program,compile(gl.VERTEX_SHADER,vertex));gl.attachShader(program,compile(gl.FRAGMENT_SHADER,fragment));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);for(const n of ['size','background','cursor'])uniform[n]=gl.getUniformLocation(program,n);gl.uniform1i(gl.getUniformLocation(program,'plate'),0);vao=gl.createVertexArray();gl.bindVertexArray(vao);const corners=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,corners);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,OpsisRainGlassData.length*16,gl.DYNAMIC_DRAW);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,4,gl.FLOAT,false,0,0);gl.vertexAttribDivisor(1,1);texture=gl.createTexture();gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,texture);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);ready=true;sync();}catch(e){console.error(e);ready=false;sync();}};img.src='light-field.png';
})();
