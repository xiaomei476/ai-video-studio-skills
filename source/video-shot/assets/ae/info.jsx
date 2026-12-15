(function(){
 var root=File($.fileName).parent.fsName;
 function save(name,str){var f=new File(root+"/"+name);f.encoding="UTF-8";f.open("w");f.write(str);f.close();}
 try{
 if(app.project && (app.project.numItems||app.project.file))throw Error("busy");
 app.open(new File(root+"/load.aep"));
 for(var i=1;i<=app.project.numItems;i++)if(app.project.item(i).name=="Load"){
 var c=app.project.item(i),r=app.project.renderQueue.items.add(c);
 save("templates.txt",r.outputModule(1).templates.join("\n"));
 break;}
 }catch(e){save("apierror.txt",String(e));}
})();
