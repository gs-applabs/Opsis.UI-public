// Pure pointer state: one instance per built-in wallpaper WebView, updated only by the existing render loop.
(function(root) {
    'use strict';
    function create() {
        let tx=.5, ty=.5, active=false, x=.5, y=.5, presence=0;
        const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
        const reset=()=>{tx=ty=x=y=.5;active=false;presence=0;};
        function sample(message) {
            active=message?.overDesktop===true && Number.isFinite(message.x) && Number.isFinite(message.y);
            tx=active?clamp(message.x,0,1):.5;
            ty=active?clamp(message.y,0,1):.5;
        }
        function step(dt,strength) {
            if(!Number.isFinite(strength)||strength<=0){reset();return {x:.5,y:.5,weight:0};}
            const a=1-Math.exp(-9*clamp(Number.isFinite(dt)?dt:0,0,.1));
            x+=(tx-x)*a; y+=(ty-y)*a;
            presence+=((active?1:0)-presence)*a;
            if(!active && Math.abs(x-.5)+Math.abs(y-.5)+presence<.0005) reset();
            return {x,y,weight:presence*clamp(strength,0,100)/100};
        }
        return {sample,step,reset};
    }
    const api={create};
    if(typeof module!=='undefined'&&module.exports)module.exports=api;
    else root.OpsisPointerMotion=api;
})(globalThis);
