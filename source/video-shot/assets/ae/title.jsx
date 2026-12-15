(function(){
var root=File($.fileName).parent.fsName;
function log(n,v){var f=new File(root+"/"+n+".txt");f.open("w");f.write(v);f.close();}
try {
 if(!app.project) app.newProject();
 if(app.project.numItems||app.project.file) throw Error("Host not empty");
 var c=app.project.items.addComp("Load",1920,1080,1,3,24);
 c.layers.addSolid([0.018,.08,.10],"Ink",1920,1080,1,3);
 function text(str,size,col,x,y){
 var l=c.layers.addText(str),s=l.property("ADBE Text Properties").property("ADBE Text Document"),t=s.value;
 t.font="MicrosoftYaHei-Bold"; t.fontSize=size;t.fillColor=col;s.setValue(t);
 l.position.setValue([x,y]);return l;}
 text("LOCAL    /    01                                    MODEL    MEMORY",30,[.32,.83,.74],195,185);
 text("第一次回答之前",115,[.95,.99,.97],189,405);
 var b=text("正在读取模型",55,[1,.65,.34],195,564);
 for(var i=0;i<24;i++){
 var bar=c.layers.addSolid(i===23?[1,.63,.34]:[.29,.92,.79],"page"+i,48,140,1,3);
 bar.position.setValue([220+64*i,735]);bar.opacity.setValueAtTime(.1+i*.095,14);bar.opacity.setValueAtTime(.32+i*.095,100);}
 b.opacity.setValueAtTime(0,20);b.opacity.setValueAtTime(.45,100);
 app.project.save(new File(root+"/load.aep"));
 log("ready",app.version);
}catch(e){log("error",String(e));}
})();
