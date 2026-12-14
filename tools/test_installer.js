#!/usr/bin/env node
// Exercise the installer itself against the pinned DM32 loader protocol.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('Installer/index.html','utf8').split('<script>')[1].split('</script>')[0];
const element=()=>({style:{},classList:{add(){},remove(){},contains(){return false;}},appendChild(){},querySelector:element,offsetWidth:220});
const crc=b=>{let c=0;for(const v of b){c^=v<<8;for(let j=0;j<8;j++)c=((c<<1)^((c&32768)?0x1021:0))&65535;}return c;};
function context(){const c={console,TextEncoder,TextDecoder,Uint8Array,Date,Math,Error,Promise,setTimeout,clearTimeout,document:{getElementById:element,createElement:element,querySelectorAll:()=>[]}};vm.createContext(c);vm.runInContext(source,c);return {c,run:x=>vm.runInContext(x,c)};}
(async()=>{
 const vendor=fs.readFileSync(process.argv[2]||'build/release/baofeng-promiscuwu-moan-dm32-049.bin');
 for(const nak of [false,true]){
  const {c,run}=context();c.vendor=new Uint8Array(vendor);
  assert.equal(run('checkFirmware(vendor).length'),vendor.length-256);
  assert.equal(run('crc16(new TextEncoder().encode("123456789"),0,9)'),0x31c3);
  c.invalid=new Uint8Array(256);assert.throws(()=>run('checkFirmware(invalid)'),/vendor-update/);
  let reply=[],phase=0,block=1,retried=false,eot=false;
  c.hostWrite=async bytes=>{
   const b=Buffer.from(bytes);
   if(phase===0){assert.equal(b.toString('hex'),'52');reply.push(6);phase++;}
   else if(phase===1){assert.equal(b.toString('hex'),'4d00000001');reply.push(0x4d,1,9);phase++;}
   else if(phase===2){assert.equal(b.toString('hex'),'06');reply.push(...Buffer.from('BFUV32-V2'));phase++;}
   else if(phase===3){assert.equal(b.toString('hex'),'4500000000');reply.push(6);phase++;}
   else if(phase===4||phase===5){assert.equal(b[0],phase===4?0x31:1);reply.push(0x43);phase++;}
   else if(phase===6){assert.equal(b.length,132);assert.equal(b.readUInt16BE(130),crc(b.subarray(2,130)));assert(b.subarray(2,130).includes(Buffer.from('firmware.bin\0'+(vendor.length-256))));reply.push(6,0x43);phase++;}
   else if(b.length===1&&b[0]===2){reply.push(0x43);}
   else if(b.length===1028){
    assert.equal(b[0],block&255);assert.equal(b[1],255-(block&255));assert.equal(b.readUInt16BE(1026),crc(b.subarray(2,1026)));
    const wanted=Buffer.alloc(1024);vendor.subarray(256+(block-1)*1024,256+block*1024).copy(wanted);assert(b.subarray(2,1026).equals(wanted));
    if(nak&&block===3&&!retried){retried=true;reply.push(0x15);}else{block++;reply.push(6);}
   }else{assert.equal(b.toString('hex'),'04');eot=true;}
  };
  c.hostRead=async()=>{assert(reply.length,'empty reply');return reply.shift();};run('write=hostWrite;readByte=hostRead');
  await run('hello()');await run('install(checkFirmware(vendor))');assert.equal(block-1,Math.ceil((vendor.length-256)/1024));assert.equal(reply.length,0);assert(eot);assert.equal(retried,nak);
 }
 // The browser ReadableStream may combine bytes or split a reply anywhere.
 const {c,run}=context();let chunks=[[6,0x43],[],[0x4d],[1,9]],resolveRead;
 c.streamRead=()=>chunks.length?Promise.resolve({value:new Uint8Array(chunks.shift()),done:false}):new Promise(r=>{resolveRead=r;});
 run('reader={read:streamRead};readPump=pumpSerial()');
 assert.deepEqual(Array.from(await run('readN(5,1000)')),[6,0x43,0x4d,1,9]);resolveRead({done:true});await run('readPump');
 console.log('PASS: real installer handshake, model, wrapper, every block/CRC, NAK retry, EOT, fragmented serial replies');
})().catch(e=>{console.error(e);process.exitCode=1;});
