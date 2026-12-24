# EFC Workshop

Browse community assets at [EFC Workshop](https://embodied-fc.github.io/workshop/). Workshop lists assets for EFC Studio, Lab and Arena: teams, tactics, skills, models, stadiums, replays, datasets, and more. Each listing points to an immutable Git commit in its creator's repository. Large files stay in that repository's GitHub Releases.

`catalog.json` is the generated public index for Workshop clients. The first listings link to the official **EFC Starter Team** and **Walk Starter**. `NOASSERTION` means their source does not state a license; it does not grant redistribution rights.

Any asset can declare [Studio SDK nodes](CONTRIBUTING.md#studio-sdk-nodes). Studio builds with Workshop node installation use the declared Python module or provide a local path node for assets without one. The catalog validates the source file as text without executing it.

To add or update an asset, [publish its metadata in your own repository, then open a catalog pull request](CONTRIBUTING.md). For a local preview of catalog changes, run `python3 scripts/workshop_catalog.py` and open the resulting `catalog.json`; the website and compatible Studio builds show the published catalog.

```sh
python3 scripts/workshop_catalog.py          # rebuild catalog.json
python3 scripts/workshop_catalog.py --check  # verify the generated file
python3 -I -m unittest discover -s tests      # run without fetching author assets
```

Workshop's automated check validates listing data. It does not run projects or certify downloads or images. See the [trust model](SECURITY.md).

An optional strategy image is only for `team` assets in Arena Quick Game. It is pinned by GHCR digest, declares its own source build revision, and uses the Arena Pilot stdio JSON protocol. See the [image and OCI label contract](CONTRIBUTING.md#team-strategy-images). It does not qualify for League or real hardware.

Workshop normally publishes an updated index after a merge. Maintainers can also dispatch the **Workshop catalog** workflow on `main` to regenerate it.

## License

Content in this repository owned by Embodied FC contributors is licensed under [MITNC-1.0](LICENSE). Community assets listed in the catalog and third-party materials are governed by their own licenses; this repository does not grant rights to them. Check each asset's source and license before use.
