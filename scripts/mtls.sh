#!/usr/bin/env bash
# Private CA + client certificates for the reverse proxy's external vhosts.
#
#   scripts/mtls.sh init-ca            create the CA (once)
#   scripts/mtls.sh issue <name>       issue <name>.p12 (+ PEM pair) for one device
#   scripts/mtls.sh show               print CA cert + fingerprints for inventory
#
# Everything is written to $MTLS_DIR (default ~/.local/share/homeserver-mtls),
# never into the repo. Keep ca.key and the .p12 files in Proton Pass and delete
# them here afterwards; the proxy only ever needs ca.crt and the fingerprints.
set -euo pipefail
umask 077

MTLS_DIR="${MTLS_DIR:-$HOME/.local/share/homeserver-mtls}"
CA_DAYS=3650
CLIENT_DAYS=1095
mkdir -p "$MTLS_DIR"

fingerprint() {
  openssl x509 -in "$1" -noout -fingerprint -sha1 | cut -d= -f2 | tr -d ':' | tr 'A-F' 'a-f'
}

case "${1:-}" in
  init-ca)
    [ ! -e "$MTLS_DIR/ca.key" ] || { echo "CA already exists in $MTLS_DIR" >&2; exit 1; }
    openssl ecparam -name prime256v1 -genkey -noout -out "$MTLS_DIR/ca.key"
    openssl req -x509 -new -key "$MTLS_DIR/ca.key" -sha256 -days "$CA_DAYS" \
      -subj "/CN=homeserver client CA" \
      -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
      -addext "keyUsage=critical,keyCertSign,cRLSign" \
      -out "$MTLS_DIR/ca.crt"
    echo "CA created: $MTLS_DIR/ca.crt"
    ;;
  issue)
    name="${2:?usage: mtls.sh issue <name>}"
    [[ $name =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "name: lowercase letters, digits, dashes" >&2; exit 1; }
    [ -e "$MTLS_DIR/ca.key" ] || { echo "no CA key in $MTLS_DIR (run init-ca or restore it)" >&2; exit 1; }
    [ ! -e "$MTLS_DIR/$name.crt" ] || { echo "$name already issued" >&2; exit 1; }
    openssl ecparam -name prime256v1 -genkey -noout -out "$MTLS_DIR/$name.key"
    openssl req -new -key "$MTLS_DIR/$name.key" -subj "/CN=$name" -out "$MTLS_DIR/$name.csr"
    openssl x509 -req -in "$MTLS_DIR/$name.csr" -CA "$MTLS_DIR/ca.crt" -CAkey "$MTLS_DIR/ca.key" \
      -CAcreateserial -sha256 -days "$CLIENT_DAYS" \
      -extfile <(printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth\n') \
      -out "$MTLS_DIR/$name.crt" 2>/dev/null
    rm -f "$MTLS_DIR/$name.csr"
    password="$(openssl rand -base64 18)"
    openssl pkcs12 -export -name "$name" -inkey "$MTLS_DIR/$name.key" -in "$MTLS_DIR/$name.crt" \
      -certfile "$MTLS_DIR/ca.crt" -passout "pass:$password" -out "$MTLS_DIR/$name.p12"
    printf '%s\n' "$password" > "$MTLS_DIR/$name.p12.password"
    echo "issued $name (valid $CLIENT_DAYS days)"
    echo "  bundle:      $MTLS_DIR/$name.p12 (password in $name.p12.password)"
    echo "  fingerprint: $(fingerprint "$MTLS_DIR/$name.crt")"
    ;;
  show)
    cat "$MTLS_DIR/ca.crt"
    for cert in "$MTLS_DIR"/*.crt; do
      [ "$cert" = "$MTLS_DIR/ca.crt" ] && continue
      printf '%s: "%s"  # expires %s\n' "$(basename "$cert" .crt)" "$(fingerprint "$cert")" \
        "$(openssl x509 -in "$cert" -noout -enddate | cut -d= -f2)"
    done
    ;;
  *)
    sed -n '2,10p' "$0" >&2
    exit 1
    ;;
esac
