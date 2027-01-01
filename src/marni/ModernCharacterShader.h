// Port addition: how people and creatures take the room's light. One text for
// HLSL and GLSL, after ModernLightingShader and a CH_TEX(uv) that reads the
// model's picture. The materials are EntityMaterial (MarniDX.h).
#pragma once
inline const char* ModernCharacterShader() { return R"(
float chLight(F2 uv){return dot(CH_TEX(uv).rgb,F3(.3,.5,.2));}
// The picture carries the folds, seams and straps as paint: its slopes tilt the
// surface. `along` and `down` are one screen pixel in the picture and the room.
F3 chRelief(F2 uv,F2 uvx,F2 uvy,F3 along,F3 down,F3 n,float amount,float here,float reach){
 // Never finer than the picture itself.
 float wide=max(1.0,reach/max(max(length(uvx),length(uvy)),.00001));
 float dx=clamp(chLight(uv+uvx*wide)-here,-.16,.16),dy=clamp(chLight(uv+uvy*wide)-here,-.16,.16);
 F3 r1=cross(down,n),r2=cross(n,along);float det=dot(along,r1);
 F3 slope=(r1*dx+r2*dy)*(det<0.0?-1.0:1.0);
 return normalize(n*max(abs(det)*wide,.00001)-slope*amount);
}
F3 chShade(F3 tint,F2 uv,F3 p,F3 normal,float material,F3 camera){
 float kind=floor(material+.5);F2 uvx=ML_DDX(uv),uvy=ML_DDY(uv);F3 along=ML_DDX(p),down=ML_DDY(p);
 F3 paint=CH_TEX(uv).rgb;F3 albedo=paint*tint;F3 n=normal/max(length(normal),.0001);
 // No plane of its own for the shadow test: across small round shapes that plane is noise.
 F3 none=F3(0,0,0);
 if(kind<.5)return mlShadeSurfacePrepared(albedo,p,n,1.0,0.0,camera,1.0,.75,0.0,0.0,none)+mlSoftFill(albedo,p,n,camera);
 // cloth, skin, leather, metal, hair, flesh
 float rough=.86,metal=0.0,fine=34.0,broad=90.0,fill=1.0,gloss=0.0;
 if(kind>1.5){rough=.55;fine=5.0;broad=26.0;fill=1.25;}
 if(kind>2.5){rough=.46;fine=26.0;broad=50.0;fill=1.0;gloss=.10;}
 if(kind>3.5){rough=.34;metal=.75;fine=14.0;broad=20.0;gloss=.30;}
 if(kind>4.5){rough=.50;metal=0.0;fine=60.0;broad=40.0;gloss=.05;}
 if(kind>5.5){rough=.36;fine=40.0;broad=70.0;gloss=.16;}
 float here=dot(paint,F3(.3,.5,.2));
 F3 first=chRelief(uv,uvx,uvy,along,down,n,fine,here,.0012);
 F3 second=chRelief(uv,uvx,uvy,along,down,n,broad,here,.0060);
 F3 bent=normalize(first+second);
 // Never turned away from the eye by the relief alone.
 F3 view=normalize(camera-p);bent=normalize(bent+view*max(.05-dot(bent,view),0.0));
 F3 lit=mlShadeSurfacePrepared(albedo,p,bent,1.0,0.0,camera,1.0,rough,metal,gloss,none);
 // Light goes a little way through skin and comes out red.
 F3 through=(kind>1.5 && kind<2.5)?F3(1.16,.92,.84):F3(1,1,1);
 return lit+mlSoftFill(albedo,p,bent,camera)*through*fill;
}
)"; }
