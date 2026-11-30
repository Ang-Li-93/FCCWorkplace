#!/usr/bin/env bash
# publish_bib_lcc.sh - stage and publish FCC/MAPS/BIB_LCC/{SR_Halo,SR_Core,IPC,qq,compare} on the share site, plus the
# index pages (BIB_LCC/README.md, BIB_SR_LCC/README.md), the SR walkthrough (as README.md, IPC link rewritten) and
# BIB_STUDIES.md. Needs a valid CERN Kerberos ticket (kinit lia@CERN.CH). The remote BIB_LCC tree is emptied first.
#   bash fcc_maps_wrapper_pixesl/analysis/publish_bib_lcc.sh
set -u
HERE="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
REPO_ROOT="$( cd "$HERE/../.." >/dev/null 2>&1 && pwd )"
STAGE="${REPO_ROOT}/outputs/BIB/BIB_LCC_site"
SRV=root://eosuser.cern.ch
BASE=/eos/user/l/lia/www/FCC/MAPS
export KRB5CCNAME="${KRB5CCNAME:-FILE:/usatlas/u/ali3/krb5cc_101884}"
xrdfs $SRV ls "$BASE" >/dev/null 2>&1 || { echo "no access to EOS: run kinit lia@CERN.CH first" >&2; exit 1; }
python3 "$HERE/stage_bib_lcc.py" --out "$STAGE" || exit 1
wipe() {    # empty and remove a remote directory (EOS keeps hidden .sys.v# version copies, harmless)
    for f in $(xrdfs $SRV ls -R "$1" 2>/dev/null | grep -v '/\.sys\.v#\.' | sort -r); do
        if xrdfs $SRV stat "$f" 2>/dev/null | grep -q IsDir; then xrdfs $SRV rmdir "$f" >/dev/null 2>&1; else xrdfs $SRV rm "$f" >/dev/null 2>&1; fi
    done
    xrdfs $SRV rmdir "$1" >/dev/null 2>&1
}
echo "[publish] emptying $BASE/BIB_LCC"; wipe "$BASE/BIB_LCC"
echo "[publish] uploading $(find "$STAGE" -type f | wc -l) files"
xrdcp -r -f -s "$STAGE" "$SRV/$BASE/" || exit 1          # creates BASE/BIB_LCC_site
xrdfs $SRV mv "$BASE/BIB_LCC_site" "$BASE/BIB_LCC" || exit 1
xrdcp -f "$REPO_ROOT/outputs/BIB/README_share_BIB_LCC.md" "$SRV/$BASE/BIB_LCC/README.md"
xrdcp -f "$REPO_ROOT/outputs/BIB/README_share_SR_LCC.md" "$SRV/$BASE/BIB_SR_LCC/README.md"
TMP=$(mktemp); sed 's#(BIB_IPC_WALKTHROUGH.md)#(https://angli-share.web.cern.ch/FCC/MAPS/BIB_IPC_LCC/walkthrough/)#' "$REPO_ROOT/documents/BIB_SR_WALKTHROUGH.md" > "$TMP"
xrdcp -f "$TMP" "$SRV/$BASE/BIB_SR_LCC/walkthrough/README.md"; rm -f "$TMP"
xrdcp -f "$REPO_ROOT/documents/BIB_STUDIES.md" "$SRV/$BASE/BIB_SR_LCC/walkthrough/BIB_STUDIES.md"
xrdcp -f "$REPO_ROOT/documents/BIB_STUDIES.md" "$SRV/$BASE/BIB_IPC_LCC/walkthrough/BIB_STUDIES.md"
echo "[publish] remote: $(xrdfs $SRV ls -R "$BASE/BIB_LCC" | grep -v '/\.sys\.v#\.' | grep -c -E '\.(png|pdf|md|csv|npz|json|txt)$') files -> https://angli-share.web.cern.ch/FCC/MAPS/BIB_LCC/"
