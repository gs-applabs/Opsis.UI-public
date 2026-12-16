"""Visual presets for the existing R161 authored reactive fire solver.

Normalized Z/Y/X emitter coordinates. These are artistic profiles, not
calibrated fuel chemistry or fire engineering models.
"""
def burner(center,sigma,fuel,ignition,pulse=.15,cycles=2):
    return dict(center=center,sigma=sigma,fuel=fuel,ignition=ignition,pulsation=pulse,cycles=cycles)

def vent(center,sigma,rate):
    return dict(center=center,sigma=sigma,rate=rate)

def combustion_preset(style):
    # Fresh independent lists on every call; no mutation of the presets.
    if style=='torch':
        emit=[burner([.5,.84,.5],[.065,.07,.065],.95,2.4,.28,4)];wind=[0,0,.1]
    elif style=='pool':
        emit=[burner([.5,.86,.5],[.18,.06,.30],1.3,1.8,.22,3)];wind=[0,0,.15]
    elif style=='jet':
        emit=[burner([.5,.78,.26],[.08,.10,.08],1.4,2.5,.18,4),
              burner([.5,.66,.48],[.08,.09,.13],.7,1.3,.24,3)];wind=[0,-.55,1.1]
    elif style=='wildfire':
        emit=[burner([.5,.82,x],[.16,.09,.085],.68,1.25,.4,3+i) for i,x in enumerate((.18,.40,.62,.84))];wind=[0,-.15,.85]
    elif style=='smolder':
        emit=[burner([.5,.85,.5],[.23,.055,.23],.85,.55,.13,2)];wind=[0,0,.12]
    elif style=='campfire':
        emit=[burner([.5,.86,x],[.11,.08,.105],.72,1.6,.35,3) for x in (.40,.60)];wind=[0,0,.22]
    elif style=='wreck_fire':
        emit=[burner([.43,.74,.3],[.13,.14,.12],.8,1.65,.3,4),
              burner([.57,.82,.7],[.15,.07,.15],1.0,1.9,.36,3)];wind=[0,0,.45]
    elif style=='embers':
        emit=[burner([.5,.88,.5],[.17,.045,.30],.45,.85,.6,6)];wind=[0,-.1,.4]
    else:raise ValueError('unknown combustion style')
    return {'emitters':emit,'vents':[vent([.5,.15,.5],[.5,.16,.5],2.),
                                    vent([.5,.9,.5],[.5,.08,.5],.55)],'wind':wind}
