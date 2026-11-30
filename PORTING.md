# Porting notes

This is the initial engineering inventory for adapting the Termux Android app to the apkc project layout. It is not evidence that a build works.

## Repositories inspected

- Source: `termux/termux-app`, default branch `master`
- Builder: `Leonisaurov/apkc`, default branch `master`
- The source app is a GPL-3.0-only project. It also contains separately licensed terminal emulator and shared-library code; their notices must remain with the corresponding files.

## Revisions used for the initial inspection

These are source snapshots, not a claim that the app builds with apkc:

- Termux app: `termux/termux-app@8629e632fcb95da272221be327db653fb24befe9` (2026-09-26)
- apkc: `Leonisaurov/apkc@e7bfd01bdd76f829fe6a714dabb0749298efb629` (2026-10-26)

Future importer work should pin and update these deliberately.

## Current build inputs

The source app has four Gradle modules: `app`, `termux-shared`, `terminal-emulator`, and `terminal-view`. The app uses Java sources, Android resources and manifest features, AndroidX/Material/Guava/Markwon libraries, and native code. The build also selects a Termux package/bootstrap variant and generates build-time values.

apkc's simple project input understands Java source, Android resources, a manifest, dependency JARs, native shared libraries and assets. It does not directly import Gradle modules or resolve/merge AAR manifests, classes and resources. The current app therefore cannot be built by pointing apkc at a copy of the upstream tree.

## Required work

1. Pin an upstream Termux revision and record the exact apkc revision used.
2. Add a deterministic importer that stages all app and internal-module Java sources, resources and manifest values into the apkc layout.
3. Resolve each Android AAR dependency and merge its classes, resources, manifest entries, and license notice without losing resource namespaces or IDs.
4. Produce the required native libraries for supported ABIs and package the matching Termux bootstrap variant and assets.
5. Replace Gradle-generated constants with reproducible generated source compatible with apkc; preserve version and package-variant behavior.
6. Build with apkc and compare manifest, resources, native libraries, and app behavior against an upstream debug build.
7. Document install/signing differences. A debug key must be generated locally and must never be committed.

## Acceptance criteria

- A clean checkout with documented JDK, Android SDK/NDK, and apkc versions can stage and build without Gradle producing the final APK.
- The resulting APK installs and launches on a supported Android device, initializes the expected bootstrap, displays a working terminal, and does not claim compatibility with plugins unless their shared signing and package requirements are satisfied.
- CI can repeat the build from pinned sources; no credentials or private signing material are required.

## Known limitation

Until the importer and native/bootstrap path above exist, this repository is a porting workspace only. A successful build of a tiny apkc template app would not validate the Termux port.
