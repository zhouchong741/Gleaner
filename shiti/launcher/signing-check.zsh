#!/bin/zsh
# Exercise upgrades against a disposable keychain. Never address real app records.
set -euo pipefail
umask 077
cd "${0:A:h}"
signing_id=$(/usr/bin/python3 -I -B signing.py)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/shiti-sign.XXXXXXXX")
kc="$tmp/fixture.keychain-db"
cleanup() {
  if [[ -f "$kc" ]]; then /usr/bin/security delete-keychain "$kc" || return 1; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
cat > "$tmp/probe.m" <<'OBJC'
#import <Foundation/Foundation.h>
#import <Security/Security.h>

// This test keychain only contains a known sentinel.
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 2 || SecKeychainSetUserInteractionAllowed(false)) return 1;
        SecKeychainRef kc = NULL;
        const char password[] = "test-only";
        OSStatus err;
        if (BUILD == 1) {
            err = SecKeychainCreate(argv[1], sizeof(password)-1, password, false, NULL, &kc);
        } else {
            err = SecKeychainOpen(argv[1], &kc);
            if (!err) err = SecKeychainUnlock(kc, sizeof(password)-1, password, true);
        }
        if (err) { fprintf(stderr, "test keychain: %d\n", (int)err); return 1; }
        NSMutableDictionary *query = [@{
            (__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
            (__bridge id)kSecAttrService:@"local.paper.shiti.signingcheck",
            (__bridge id)kSecAttrAccount:@"fixture"
        } mutableCopy];
        NSData *data = [@"synthetic fixture" dataUsingEncoding:NSUTF8StringEncoding];
        if (BUILD == 1) {
            query[(__bridge id)kSecUseKeychain] = (__bridge id)kc;
            query[(__bridge id)kSecValueData] = data;
            err = SecItemAdd((__bridge CFDictionaryRef)query, NULL);
        } else {
            query[(__bridge id)kSecMatchSearchList] = @[(__bridge id)kc];
            query[(__bridge id)kSecReturnData] = @YES;
            CFTypeRef raw = NULL;
            err = SecItemCopyMatching((__bridge CFDictionaryRef)query, &raw);
            NSData *result = CFBridgingRelease(raw);
            if (!err && ![data isEqualToData:result]) err = errSecDecode;
        }
        CFRelease(kc);
        printf("build %d, UI disabled, status %d\n", BUILD, (int)err);
        if (BUILD == 3) return err != errSecInteractionNotAllowed && err != errSecAuthFailed;
        return err != errSecSuccess;
    }
}
OBJC
for n in 1 2 3; do
  bid=local.paper.shiti.signingcheck
  if (( n == 3 )); then bid+=.other; fi
  requirement="identifier \"$bid\" and certificate leaf = H\"$signing_id\""
  clang -fobjc-arc -Wno-deprecated-declarations -framework Security -framework Foundation \
    -DBUILD=$n "$tmp/probe.m" -o "$tmp/test$n"
  /usr/bin/codesign -f -i "$bid" --sign "$signing_id" --keychain "$HOME/Library/Keychains/login.keychain-db" \
    --timestamp=none -r="designated => $requirement" "$tmp/test$n"
  /usr/bin/codesign --verify --strict -R="$requirement" "$tmp/test$n"
done
cdhash() { /usr/bin/codesign -dvvv "$1" 2>&1 | sed -n 's/^CDHash=//p'; }
[[ "$(cdhash "$tmp/test1")" != "$(cdhash "$tmp/test2")" ]]
"$tmp/test1" "$kc"
"$tmp/test2" "$kc"
"$tmp/test3" "$kc"
print "PASS 固定签名跨版本读取，其他应用标识被拒绝"
