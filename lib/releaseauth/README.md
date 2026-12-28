# MC7510 release bundles

These host tools create and verify signed MC7510 application bundle manifests. They are separate from the universal installer, APK publication and board boot signing.

From this directory, with the Go toolchain available, run the tests and build the commands outside Git.

```sh
GOPROXY=off go test ./...
out=$(mktemp -d)
go build -trimpath -o "$out/sc-release-sign" ./cmd/sc-release-sign
go build -trimpath -o "$out/sc-release-verify" ./cmd/sc-release-verify
```

## Verify a bundle

Obtain the trusted public authority independently of the bundle. Set `AUTHORITY` to the trusted JSON file, `BUNDLE` to the bundle directory and `RELEASE` to the expected ID.

```sh
"$out/sc-release-verify" -authority "$AUTHORITY" -bundle "$BUNDLE" -release "$RELEASE"
```

Verification checks the signature, release identity and the hashes of the three files. It does not execute the package.

## Sign on an authorised host

Keep signing keys private to their host. Build the signer for that host and move only the unsigned files there. Use the release identifier from the build and the SHA-256 of the accepted manifest. The bundle directory must contain `$RELEASE.tar`, `release-tool` and `install.sh`. Start with a fresh staging directory because signing writes `BUNDLE.json`.

```sh
"$out/sc-release-sign" -key "$KEY" -bundle "$BUNDLE" -release "$RELEASE" -manifest "$MANIFEST_SHA256"
"$out/sc-release-verify" -authority "$AUTHORITY" -bundle "$BUNDLE" -release "$RELEASE"
```

Use the matching authority and an owner-only Ed25519 PKCS#8 key file. Keep development and production identities separate. Never commit key material or bundle output.
