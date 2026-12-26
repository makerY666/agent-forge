'use strict';
// Use the project's one interpreter for examples, site generation and the local server.
const fs=require('node:fs');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const local=path.join(__dirname,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
const python=fs.existsSync(local)?local:(process.env.PYTHON || 'python');
const check=spawnSync(python,['-c','import sys; sys.exit(sys.version_info < (3, 11))'],{windowsHide:true});
if(check.status!==0){
  throw new Error('本课程要求 Python 3.11 或更高版本。请按第 00 章在项目根目录创建并激活 .venv。');
}
module.exports=python;
if(require.main===module){
  const result=spawnSync(python,['-X','utf8',...process.argv.slice(2)],{stdio:'inherit',windowsHide:true});
  if(result.error)throw result.error;
  process.exitCode=result.status??1;
}
