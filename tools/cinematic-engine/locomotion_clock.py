"""Distance-clock animation for authored in-place GLB locomotion clips.

Reuses the existing GLB skin/morph sampler. No skeletal synthesis, foot IK,
retargeting, or root-motion extraction is claimed.
"""
import math
import numpy as np
from actor_path import scalar
from gltf_graph import animation_channels


class LocomotionClock:
    def __init__(self,actor,model,animation,settings,duration):
        if not hasattr(actor,'travel_distance'):
            raise ValueError('locomotion requires path or group travel distance')
        if not isinstance(settings,dict) or set(settings)-{'kind','stride_m','phase','clip_start','clip_end','loop_tolerance','in_place'}:
            raise ValueError('invalid locomotion options')
        if settings.get('in_place') is not True:raise ValueError('authored in-place clip declaration required')
        kind=settings.get('kind','walk')
        if kind not in ('walk','run','trot','gallop','fly','swim','crawl'):raise ValueError('invalid locomotion kind')
        self.actor=actor;self.duration=duration;self.kind=kind
        stride=scalar(settings['stride_m'],.01,100,'distance per full gait cycle')
        self.phase=scalar(settings.get('phase',0),0,1,'gait phase')
        self.start=scalar(settings.get('clip_start',0),0,3600,'clip start')
        self.end=scalar(settings['clip_end'],.001,3600,'clip end')
        if self.end<=self.start:raise ValueError('empty locomotion clip')
        # Admit clip range against actual animation timestamps, not recipe length.
        channels=list(animation_channels(model.doc,animation,model.nodes))
        if not channels:raise ValueError('empty locomotion animation')
        maximum=0.
        for _,_,s,_ in channels:
            ts=model.accessor(s['input']).ravel()
            if not len(ts) or not np.isfinite(ts).all() or ts[0]<0 or np.any(np.diff(ts)<=0):
                raise ValueError('invalid locomotion key times')
            maximum=max(maximum,float(ts[-1]))
        if self.end>maximum+1e-6:raise ValueError('locomotion clip exceeds animation duration')
        self.origin=actor.travel_distance(0)
        self.distance=actor.travel_distance(duration)-self.origin
        if not math.isfinite(self.distance) or self.distance<0:raise ValueError('invalid gait travel distance')
        tolerance=scalar(settings.get('loop_tolerance',.05),0,.1,'loop tolerance')
        if self.distance<1e-8:
            self.cycles=0;self.effective_stride=stride
        else:
            exact=self.distance/stride;self.cycles=max(1,round(exact))
            if abs(self.cycles-exact)/exact>tolerance:raise ValueError('gait stride does not close loop within tolerance')
            self.effective_stride=self.distance/self.cycles

    def sample(self,t):
        if not math.isfinite(t):raise ValueError('invalid gait time')
        distance=self.actor.travel_distance(t%self.duration)-self.origin
        p=(self.phase+distance/self.effective_stride)%1
        return self.start+p*(self.end-self.start)
