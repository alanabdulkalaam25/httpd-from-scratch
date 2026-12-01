$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force deploy\certs | Out-Null
& "C:\Apache24\bin\openssl.exe" req -x509 -newkey rsa:2048 -sha256 -days 365 -nodes `
  -keyout deploy/certs/localhost.key -out deploy/certs/localhost.crt `
  -subj "/CN=localhost" `
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
if ($LASTEXITCODE -ne 0) { throw "OpenSSL certificate generation failed" }
& "C:\Apache24\bin\openssl.exe" x509 -in deploy/certs/localhost.crt -noout -subject -ext subjectAltName
if ($LASTEXITCODE -ne 0) { throw "Certificate verification failed" }
