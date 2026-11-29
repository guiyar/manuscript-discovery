{
  pkgs ? import <nixpkgs> { },
}:

let
  # Bundle the font set independently of the host's installed fonts.
  fonts = pkgs.symlinkJoin {
    name = "manuscript-discovery-fonts";
    paths = [
      pkgs.libertinus
      pkgs.noto-fonts
      (pkgs.callPackage ./cjk-font.nix { })
    ];
  };

  app = pkgs.callPackage ./package.nix {
    inherit fonts;
  };
in
{
  default = app;
  inherit fonts;
}
// pkgs.lib.optionalAttrs pkgs.stdenv.isLinux {
  docker = pkgs.callPackage ./docker.nix {
    inherit app;
  };
}
