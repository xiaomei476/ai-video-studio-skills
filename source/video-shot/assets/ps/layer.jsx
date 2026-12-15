#target photoshop
(function(){
var base=File($.fileName).parent.fsName;
function log(n,s){var f=new File(base+"/"+n+".txt");f.open("w");f.write(s);f.close();}
try{
 if(app.documents.length)throw Error("host already has documents");
 var d=app.documents.add(UnitValue(1920,'px'),UnitValue(1080,'px'),72,"Transfer",NewDocumentMode.RGB,DocumentFill.TRANSPARENT);
 function block(name,x,y,w,h,color){
 var l=d.artLayers.add();l.name=name;var c=new SolidColor();c.rgb.hexValue=color;
 d.selection.select([[x,y],[x+w,y],[x+w,y+h],[x,y+h]]);d.selection.fill(c);d.selection.deselect();return l;}
 function label(s,x,y,pt,c){var l=d.artLayers.add();l.kind=LayerKind.TEXT;var t=l.textItem;t.font="MicrosoftYaHei-Bold";t.contents=s;t.size=UnitValue(pt,"pt");t.position=[UnitValue(x,"px"),UnitValue(y,"px")];var cc=new SolidColor();cc.rgb.hexValue=c;t.color=cc;}
 block("plaque",130,602,1020,232,"09262F");block("signal",130,602,9,232,"69E3CA");
 label("LOCAL   /   01        •        FIRST RUN",192,674,29,"6BD8C2");label("加载模型",190,780,78,"E5F6F1");
 for(var i=0;i<5;i++){block("chunk"+i,696+i*80,729,60,52,i==4?"F5B375":"6BD8C2");d.saveAs(new File(base+"/keys/k"+i+".png"),new PNGSaveOptions(),true,Extension.LOWERCASE);}
 d.saveAs(new File(base+"/layers.psd"),new PhotoshopSaveOptions(),true,Extension.LOWERCASE);d.close(SaveOptions.DONOTSAVECHANGES);log("ready",app.version);
 if(!app.documents.length && (new File(base+"/owned.lock")).exists){
   executeAction(charIDToTypeID("quit"),new ActionDescriptor(),DialogModes.NO);
 }
}catch(e){log("error",String(e));}
})();
