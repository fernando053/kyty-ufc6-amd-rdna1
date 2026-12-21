# Security and verification

- This is a community binary distribution of emulator/patching tools for your own game dump. It is
  not affiliated with EA Sports, Take-Two or Sony.
- Download only from the canonical repository/release:
  https://github.com/fernando053/kyty-ufc6-amd-rdna1/releases
- Verify the release ZIP SHA-256 against `SHA256SUMS.txt` (and the checksum in the release notes).
  Do not trust mirrors or re-packed downloads.
- Never send game dumps, PSN credentials or firmware to anyone.
- No binaries are code-signed; Windows SmartScreen may warn. Run from an extracted folder, not from
  inside the ZIP.
- Report packaging mistakes (accidental local paths, missing notices) via a GitHub issue; do not
  include personal paths or credentials in reports. Use `tools/diagnose.ps1` after reviewing the
  generated ZIP contents.
