{
  pkgs ? import <nixpkgs> { },
}:

let
  # Bundle the font set independently of the host's installed fonts.
  fonts = pkgs.symlinkJoin {
    name = "manuscript-discovery-fonts";
    paths = [
      pkgs.libertinus
      pkgs.gentium
      pkgs.amiri
      pkgs.noto-fonts
      pkgs.noto-fonts-extra
      pkgs.noto-fonts-cjk-serif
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
