{
  description = "Manuscript Discovery: set any passage of eBible.org texts as a clean manuscript for study";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAllSystems (pkgs: import ./nix { inherit pkgs; });

      apps = forAllSystems (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.default}/bin/manuscript-discovery";
        };
      });

      devShells = forAllSystems (
        pkgs:
        let
          fonts = self.packages.${pkgs.stdenv.hostPlatform.system}.fonts;
        in
        {
          default = pkgs.mkShell {
            packages = [
              (pkgs.python3.withPackages (
                ps: with ps; [
                  fastapi
                  uvicorn
                  pydantic-settings
                  defusedxml
                  pycountry
                  cachetools
                  pytest
                  httpx
                ]
              ))
              pkgs.typst
              pkgs.minify
              pkgs.tailwindcss_4
              pkgs.nodejs
              pkgs.poppler-utils
              pkgs.hongdown
              pkgs.js-beautify
              pkgs.nixfmt-tree
              pkgs.pyright
              pkgs.ruff
            ];
            MANUSCRIPT_FONT_DIR = "${fonts}/share/fonts";
            shellHook = ''
              export PYTHONPATH="$PWD/src''${PYTHONPATH:+:$PYTHONPATH}"
              export MANUSCRIPT_DB_PATH="''${MANUSCRIPT_DB_PATH:-$PWD/data/library.sqlite}"
              echo "1) python -m manuscript_discovery ingest <folder of *_usfx.zip>"
              echo "2) python -m manuscript_discovery build-assets   (compile Tailwind + minify; the UI is unstyled until then)"
              echo "   python -m manuscript_discovery            (serves the minified build, else the readable source)"
              echo "   tailwindcss -i ui/tailwind.css -o src/manuscript_discovery/static/styles.css --watch   (while editing the UI)"
              echo "3) pytest   (UI tests need once: cd tests/ui && npm ci)"
            '';
          };
        }
      );

      nixosModules.default = import ./nix/module.nix;

      checks = forAllSystems (pkgs: {
        package = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      });
    };
}
