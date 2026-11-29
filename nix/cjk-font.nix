# Static Noto Serif CJK avoids missing glyphs in PNG export with older Typst.
{ stdenvNoCC, fetchurl }:

stdenvNoCC.mkDerivation {
  pname = "noto-serif-cjk-static";
  version = "2.003";

  src = fetchurl {
    url = "https://github.com/notofonts/noto-cjk/raw/Serif2.003/Serif/OTC/NotoSerifCJK-Regular.ttc";
    hash = "sha256-XZwxoFlgAZPJ15aKmYveiGzNx36TQAatJDtBeUxJan0=";
  };

  dontUnpack = true;
  installPhase = ''
    runHook preInstall
    install -Dm444 $src $out/share/fonts/opentype/noto-cjk/NotoSerifCJK-Regular.ttc
    runHook postInstall
  '';
}
