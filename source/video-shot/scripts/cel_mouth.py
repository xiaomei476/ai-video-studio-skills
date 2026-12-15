"""Pose a cel mouth on a clear patch of cheek. Image and colours use OpenCV BGR."""
import numpy as np
import cv2


def ramp(x):
    t=np.clip(x,0,1)
    return t*t*(3-2*t)


def pose_mouth(image, anchor, cue, *, smile=False, source_open=0., roundness=0.):
    """anchor = midpoint of original commissures x,y, width in pixels, roll in degrees.
    Alters only the mouth region. Calibrate the skin mask on the actual shot first."""
    x,y,width,roll=anchor
    state=cue['state']
    if not (image.dtype==np.uint8 and image.ndim==3 and image.shape[2]==3 and
            15<=width<=image.shape[1]/2 and isinstance(state,(int,np.integer))
            and state in (0,1,2,3) and 0<=cue['open']<=1
            and 0<=source_open<=1 and 0<=roundness<=1 and np.isfinite(anchor).all()):
        raise ValueError("Invalid plate or pose")
    r=int(width*1.08)
    a,b=round(x)-r,round(y)-r
    if min(a,b)<0 or a+2*r>image.shape[1] or b+2*r>image.shape[0]:
        raise ValueError("Anchor too near crop edge")
    region=image[b:b+2*r,a:a+2*r]
    yy,xx=np.mgrid[b:b+2*r,a:a+2*r].astype('f')
    angle=np.deg2rad(roll)
    u=((xx-x)*np.cos(angle)+(yy-y)*np.sin(angle))/width
    v=(-(xx-x)*np.sin(angle)+(yy-y)*np.cos(angle))/width
    # Fit local illumination from clean skin around the old ink. The lower bound
    # follows the original jaw, not the target vowel. Never stamp a solid skin colour.
    if smile:
        top=-.105+.025*np.maximum(1-(u/.56)**2,0)
        bottom=.15+(.275+.146*source_open)*np.maximum(1-(u/.59)**2,0)
        border=np.minimum(.58-abs(u),np.minimum(v-top,bottom-v))
        fade=.055
    else:
        border=.58-np.hypot(u*.78,(v-.043)*1.18)
        shadow=.28-np.hypot((u-.30)*.78,(v-.624)*1.10)
        border=np.maximum(border,shadow)
        fade=.105
    skin=region.astype('f')
    ring=(border>-.11)&(border<-.008)
    if not smile:ring&=(v<.72)&(v<.58+u*.43)
    features=np.stack([np.ones_like(u),u,v],axis=2)
    samples=skin[ring]
    coords=features[ring]
    if len(samples)<30:raise ValueError("Not enough surrounding skin")
    mask=np.ones(len(samples),bool)
    for _ in range(3):
        fit=np.linalg.lstsq(coords[mask],samples[mask],rcond=None)[0]
        error=np.linalg.norm(samples-coords@fit,axis=1)
        mask=error<=np.percentile(error,76)
    base=features@fit
    mix=ramp((border+.009)/fade)[:,:,None]
    patch=skin*(1-mix)+base*mix
    # A continuously varying silhouette in each pose band, asymmetric on 3/4 views.
    p=cue['open'] if state else 0.
    strength=([0,.105,.225,.36][state]*.52+.48*p*.42) if state else 0.
    extent=(.86+.10*p if smile else .94+.23*p)*(1-.26*roundness)
    h=strength*(1.16 if smile else 1.36)*(1-.13*roundness)
    pen=(.016 if smile else .049)
    sigma=max(.58,width*(.008 if smile else .018))
    dx=(u if smile else u-.035*p)/(extent/2)
    par=np.clip(1-dx*dx,0,1)
    upper=(.085-.027*p)*par if smile else (.033-.17*h)*par+.026*dx+.009*np.sin(dx*5)
    lower=upper+h*par**(.94-.31*roundness)*(1 if smile else 1+.24*dx)
    def draw(color,alpha):
        nonlocal patch
        mask=cv2.GaussianBlur(np.asarray(alpha,'f'),(0,0),sigma)[:,:,None]
        patch=patch*(1-mask)+mask*color
    ink=np.array([32,51,106]) if smile else np.array([41,49,72])
    def tint(t):
        return np.clip(base*t,0,255)
    if not state:
        # Taper the smile to the centre.
        opacity=(.39+.48*abs(dx)) if smile else (.69+.18*abs(dx))
        draw(ink,(abs(v-upper)<pen*.69)*(abs(dx)<1)*opacity)
    else:
        inner=(v>=upper)&(v<=lower)&(abs(dx)<1)
        contour=(abs(dx)<1.01)&(v>=upper-pen*.68)&(v<=lower+pen*.46)
        draw(ink,contour*.96)
        throat=np.array([42,47,105]) if smile else np.array([48,52,99])
        tongue=np.array([82,105,226]) if smile else np.array([99,122,218])
        bulge=((dx-.08)/.88)**2+((v-.071-h*.95)/(.69*h+.005))**2
        amount=ramp((1-bulge)*4)[:,:,None]
        fill=throat+(tongue-throat)*amount
        fill*=np.clip(.93+.23*v-.12*dx*dx,.76,1.08)[:,:,None]
        fill+=(np.exp(-((dx+.24)**2/.14+(v-.064-h*.91)**2/.0018))*amount[:,:,0]*14)[:,:,None]
        if not smile:
            tooth=ramp((upper+min(.065,h*.18)*par-v)*width*.9)[:,:,None]
            fill=fill*(1-tooth)+np.array([177,212,242])*tooth
        draw(fill,inner*.94)
    yp=.20+h if smile else .29+h
    dot=((u-(0 if smile else .19))/.115)**2+((v-yp)/(.011 if smile else .043))**2
    draw(tint(.62),(dot<1)*.58)
    region[:]=np.clip(patch+.5,0,255).astype('uint8')
