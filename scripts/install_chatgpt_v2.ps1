param([Parameter(Mandatory)][string]$V2)
$ErrorActionPreference='Stop'
$auth=Join-Path $V2 'rea_v2_auth.cjs'
$installer=Join-Path $V2 'install_v2.ps1'
$src=[IO.File]::ReadAllText($auth)
$setup=[IO.File]::ReadAllText($installer)
$marker='const okRedirect = u => {'
$rule='  if (typeof u === "string" && /^https:\/\/chatgpt\.com\/(connector_platform_oauth_redirect|connector\/oauth\/[a-zA-Z0-9_-]+)$/.test(u)) return true;'
$hint='  Note "ChatGPT OAuth - https://$($cfg.domain)/mcp"'
$anchor='  Note "MCP URL: https://$($cfg.domain)/mcp"'
if(!$src.Contains($marker) -or !$setup.Contains($anchor)){throw 'Unsupported REA V2 layout'}
if(!$src.Contains($rule)){$src=$src.Replace($marker,$marker+[Environment]::NewLine+$rule)}
if(!$setup.Contains($hint)){$setup=$setup.Replace($anchor,$anchor+[Environment]::NewLine+$hint)}
$src | node --check -
if($LASTEXITCODE){throw 'Invalid auth module'}
[void][scriptblock]::Create($setup)
foreach($file in @($auth,$installer)){
  $new=if($file -eq $auth){$src}else{$setup}
  if([IO.File]::ReadAllText($file) -ceq $new){continue}
  $tmp=$file+'.'+[guid]::NewGuid()
  [IO.File]::WriteAllText($tmp,$new,[Text.UTF8Encoding]::new($false))
  [IO.File]::Replace($tmp,$file,$tmp+'.bak')
}
