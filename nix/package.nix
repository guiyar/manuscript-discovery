{
  lib,
  python3Packages,
  typst,
  minify,
  tailwindcss_4,
  fonts,
}:

python3Packages.buildPythonApplication {
  pname = "manuscript-discovery";
  version = "0.1.0";
  pyproject = true;
  src = lib.cleanSource ../.;

  build-system = [ python3Packages.hatchling ];
  # Require both asset tools in the wheel build hook.
  nativeBuildInputs = [
    minify
    tailwindcss_4
  ];
  env.MANUSCRIPT_REQUIRE_MINIFY = "1";
  env.MANUSCRIPT_REQUIRE_TAILWIND = "1";
  dependencies = with python3Packages; [
    fastapi
    uvicorn
    pydantic-settings
    defusedxml
    pycountry
    cachetools
  ];

  # Use bundled Typst and fonts.
  makeWrapperArgs = [
    "--prefix"
    "PATH"
    ":"
    (lib.makeBinPath [ typst ])
    "--set-default"
    "MANUSCRIPT_FONT_DIR"
    "${fonts}/share/fonts"
  ];

  nativeCheckInputs = [
    python3Packages.pytestCheckHook
    python3Packages.httpx
    typst
  ];
  # Require successful CJK rendering during tests.
  preCheck = ''
    export MANUSCRIPT_FONT_DIR=${fonts}/share/fonts
    export MANUSCRIPT_EXPECT_CJK=1
  '';
  pythonImportsCheck = [ "manuscript_discovery" ];
  postInstallCheck = ''
    for f in index.html styles.css; do
      test -s $out/${python3Packages.python.sitePackages}/manuscript_discovery/static/dist/$f \
        || { echo "the built UI ($f) is missing from the installed package"; exit 1; }
    done
  '';

  meta = {
    description = "Set any passage of eBible.org texts as a clean manuscript for study";
    mainProgram = "manuscript-discovery";
  };
}
