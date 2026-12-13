# Microsoft Store (MSIX)

The Windows desktop app ships through the Microsoft Store, which certifies and signs the package for free.
The release workflow builds an **unsigned** `.msix` from the PyInstaller build and uploads it as the workflow
artifact `plumbgate-msix`. It is not a release asset: Windows will not install an unsigned MSIX.

One-time setup:

1. Create a free individual developer account in [Partner Center](https://partner.microsoft.com/dashboard) and
   reserve the app name **PlumbGate**.
2. In Partner Center, open *Product identity* and copy the three values into repository variables
   (*Settings → Secrets and variables → Actions → Variables*):
   - `MSIX_IDENTITY_NAME` = *Package/Identity/Name*
   - `MSIX_PUBLISHER` = *Package/Identity/Publisher* (starts with `CN=`)
   - `MSIX_PUBLISHER_DISPLAY_NAME` = *Package/Properties/PublisherDisplayName*

   Without them the package uses `Plumbnote.PlumbGate`, `CN=Plumbnote` and `Plumbnote`, which the Store rejects.

For each release:

1. Push the version tag. When the **Release** workflow finishes, download the `plumbgate-msix` artifact from its run.
2. In Partner Center, create a submission for PlumbGate, upload the `.msix` under *Packages*, and submit.

Build it locally (Windows SDK and Pillow installed):

```powershell
pyinstaller --noconfirm plumbgate.spec
python packaging/msix/build_msix.py dist\PlumbGate PlumbGate.msix
```

The manifest template is `packaging/msix/AppxManifest.xml` (full-trust desktop app, version `<version>.0`); the
Store logos are generated from `plumbgate/gui/resources/icon.ico` at build time.
