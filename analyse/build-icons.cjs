// Build only: rasterise the shared mark at native Windows shell sizes.
const fs = require("node:fs");
const {Resvg} = require("@resvg/resvg-js");
const dir = "acceleroap/static/";
const svg = fs.readFileSync(dir+"actipoche.svg");
const sizes = [16,20,24,32,40,48,64,96,128,256];
const images = sizes.map(width => new Resvg(svg, {fitTo:{mode:"width",value:width}}).render().asPng());
const header = Buffer.alloc(6 + sizes.length * 16);
header.writeUInt16LE(1,2);
header.writeUInt16LE(images.length,4);
let offset = header.length;
sizes.forEach((n,i)=>{
    const a=6+16*i;
    header[a]=header[a+1]=n%256;
    header.writeUInt16LE(1,a+4);
    header.writeUInt16LE(32,a+6);
    header.writeUInt32LE(images[i].length,a+8);
    header.writeUInt32LE(offset,a+12);
    offset+=images[i].length;
    if(n===48 || n===256) fs.writeFileSync(dir+"lab"+n+".png",images[i]);
});
fs.writeFileSync(dir+"actipoche.ico",Buffer.concat([header,...images]));
