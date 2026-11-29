{
  config,
  lib,
  pkgs,
  utils,
  ...
}:
let
  cfg = config.services.manuscript-discovery;
  exe = lib.getExe cfg.package;
  nginx = cfg.nginx;

  user = "manuscript-discovery";
  # nginx and the app meet here. The directory is 0750 and the socket 0660, both owned by the service's
  # user and group, and nginx joins that group (SupplementaryGroups below): nobody else can connect.
  socket = "/run/manuscript-discovery/app.sock";

  # Directives every proxied location shares. X-Forwarded-For is *set* to the peer address, not appended
  # to, so a client cannot seed it with an address of its choosing.
  proxy = ''
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_connect_timeout 5s;
    proxy_send_timeout 10s;
    proxy_read_timeout ${nginx.readTimeout};
    proxy_next_upstream off;
    limit_req zone=md_global burst=100 nodelay;
    limit_except GET HEAD { deny all; }
  '';

  # nginx hands the app exactly what it serves and answers 404 itself to everything else, so scanners
  # and typos never reach it. These mirror the routes in app.py (tests/test_nginx_paths.py checks
  # that they still do). The health endpoints (/healthz, /readyz, /api/health) are deliberately
  # absent: they are for whoever runs the host, over the socket, not for the world. The patterns
  # use `+`, not `{n}`, because an unquoted brace would end the location in nginx's syntax; the app
  # still validates ids and keys strictly.
  appPaths = [
    "= /"
    "= /favicon.ico"
    "~ ^/api/translations(/[A-Za-z0-9_.-]+(/outline)?)?$"
    "~ ^/api/preview/[0-9a-f]+/[0-9]+\\.png$"
  ]
  ++ map (file: "= /${file}") nginx.staticFiles;

  # A location that passes the request to the app, with the shared proxy settings and the general
  # per-client rate limit.
  toApp = {
    proxyPass = "http://manuscript-discovery";
    recommendedProxySettings = false;
    extraConfig = ''
      ${proxy}
      limit_req zone=md_other burst=60 nodelay;
    '';
  };

  # Everything the app stores lives under dataDir:
  #   web-root/     the web unit's RootDirectory: an empty skeleton that systemd fills with mounts
  #   ingest-root/  the ingestion unit's, likewise (only with sourceDir)
  #   db/           the database, library.sqlite
  # Each unit mounts only db/ (at /db inside its root), so neither can see the other's root or
  # anything else in dataDir.
  webRoot = "${cfg.dataDir}/web-root";
  ingestRoot = "${cfg.dataDir}/ingest-root";
  dbDir = "${cfg.dataDir}/db";
  dbMount = "/db"; # where both units see dbDir
  ingestUnit = "manuscript-discovery-ingest.service";
  hasSources = cfg.sourceDir != null;
  ingestUser = "manuscript-discovery-ingest";
  dbGroup = "manuscript-discovery-db";

  # Separate identities prevent a compromised web process from accessing an
  # ingestion process's /proc/<pid>/root, even during a restart.
  appEnvironment =
    lib.mapAttrs' (name: value: lib.nameValuePair "MANUSCRIPT_${lib.toUpper name}" value) cfg.settings
    // {
      MANUSCRIPT_DB_PATH = "${dbMount}/library.sqlite";
    };

  sandbox = {
    User = user;
    Group = user;
    UMask = "0077";
    MountAPIVFS = true;
    ProtectProc = "invisible";
    ProcSubset = "pid";
    WorkingDirectory = "/";
    ProtectSystem = "strict";
    ProtectHome = true;
    PrivateTmp = "disconnected";
    PrivateDevices = true;
    NoNewPrivileges = true;
    CapabilityBoundingSet = "";
    ProtectKernelTunables = true;
    ProtectKernelModules = true;
    ProtectKernelLogs = true;
    ProtectControlGroups = true;
    ProtectClock = true;
    ProtectHostname = true;
    LockPersonality = true;
    RestrictRealtime = true;
    RestrictSUIDSGID = true;
    RestrictNamespaces = true;
    SystemCallArchitectures = "native";
    RemoveIPC = true;
    MemoryDenyWriteExecute = true;
    SystemCallFilter = [
      "@system-service"
      "~@privileged"
    ];
    CPUQuota = "200%";
    CPUWeight = 50;
    MemoryHigh = "1536M";
    MemoryMax = "2G";
    MemorySwapMax = "0";
    TasksMax = 128;
    IOWeight = 50;
    LimitNOFILE = 4096;
    LimitCORE = 0;
    LogRateLimitIntervalSec = "30s";
    LogRateLimitBurst = 200;
  };
in
{
  options.services.manuscript-discovery = {
    enable = lib.mkEnableOption "the Manuscript Discovery web service";
    package = lib.mkOption {
      type = lib.types.package;
      default = (import ./default.nix { inherit pkgs; }).default;
      description = "The manuscript-discovery package to run.";
    };
    dataDir = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/manuscript-discovery";
      description = ''
        Absolute path to the directory that holds everything the app stores. Use a dedicated
        directory; tmpfiles manages it.
      '';
    };
    sourceDir = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = ''
        Folder of eBible *_usfx.zip files. When set, it is ingested before every start; files
        whose hash is unchanged are skipped, so only new or changed translations cost time.
      '';
    };
    settings = lib.mkOption {
      type = lib.types.attrsOf lib.types.str;
      default = { };
      example = {
        max_waiting = "32";
        log_level = "warning";
      };
      description = "Any other application setting, as MANUSCRIPT_<NAME> environment variables (see settings.py).";
    };
    host = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Address to listen on. Unused with nginx.enable, which uses a Unix socket.";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 8000;
      description = "Port to listen on. Unused with nginx.enable, which uses a Unix socket.";
    };
    openFirewall = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Open the listening port: 80 and 443 with nginx.enable, otherwise the app's own port.";
    };

    nginx = {
      enable = lib.mkEnableOption ''
        a hardened nginx in front of the app. The app then listens on a Unix socket only (no TCP port,
        and a unit with no network at all), and nginx terminates TLS, redirects HTTP, rate-limits the
        expensive routes, restricts methods, hides the health endpoints and answers 404 to any path
        the app does not serve'';
      domain = lib.mkOption {
        type = lib.types.nullOr lib.types.str;
        default = null;
        example = "manuscripts.example.org";
        description = "The public host name nginx serves (server_name, and the ACME certificate's name).";
      };
      acme = lib.mkOption {
        type = lib.types.bool;
        default = true;
        description = ''
          Obtain and renew a Let's Encrypt certificate. This needs security.acme.acceptTerms and
          security.acme.defaults.email to be set, and port 80 reachable. With false, provide the
          certificate yourself on services.nginx.virtualHosts.<domain>.
        '';
      };
      rateLimit = {
        preview = lib.mkOption {
          type = lib.types.strMatching "[0-9]+r/[sm]";
          default = "5r/s";
          description = "Per-client rate for the live preview (bursts of 20 are allowed). The page asks at most about twice a second.";
        };
        pdf = lib.mkOption {
          type = lib.types.strMatching "[0-9]+r/[sm]";
          default = "10r/m";
          description = "Per-client rate for PDF downloads, the most expensive request (bursts of 5 are allowed). Plain-text requests do not count.";
        };
        other = lib.mkOption {
          type = lib.types.strMatching "[0-9]+r/[sm]";
          default = "30r/s";
          description = "Per-client rate for everything else (bursts of 60 are allowed).";
        };
      };
      staticFiles = lib.mkOption {
        type = lib.types.listOf (lib.types.strMatching "[A-Za-z0-9_.-]+");
        default = [
          "index.html"
          "styles.css"
        ];
        description = ''
          The files the UI is made of (src/manuscript_discovery/static), served at the site root.
          nginx passes these paths to the app and answers 404 to every other path the app does not
          serve. Add a file here when adding one to the UI.
        '';
      };
      readTimeout = lib.mkOption {
        type = lib.types.str;
        default = "45s";
        description = "How long nginx waits for the app. Keep it above MANUSCRIPT_TIMEOUT_S (default 30 s), which is how long one render may take.";
      };
    };
  };

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      {
        assertions = [
          {
            assertion =
              lib.hasPrefix "/" cfg.dataDir
              && lib.all (part: part != "" && part != "." && part != "..") (
                lib.splitString "/" (lib.removePrefix "/" cfg.dataDir)
              );
            message = "services.manuscript-discovery.dataDir must be an absolute, normalised path to a dedicated directory (not /).";
          }
          {
            assertion = !nginx.enable || nginx.domain != null;
            message = "services.manuscript-discovery.nginx.enable needs services.manuscript-discovery.nginx.domain.";
          }
        ];

        # os.cpu_count() is not the unit's CPUQuota. Keep the shared-server defaults
        # conservative; explicit settings on the host take precedence.
        services.manuscript-discovery.settings = {
          max_concurrent = lib.mkDefault "1";
          max_waiting = lib.mkDefault "4";
          typst_jobs = lib.mkDefault "2";
        };

        users.users.${user} = {
          isSystemUser = true;
          group = user;
        };
        users.groups.${user} = { };
        users.groups.${dbGroup} = { };
        users.users.${ingestUser} = lib.mkIf hasSources {
          isSystemUser = true;
          group = dbGroup;
        };

        systemd.services.manuscript-discovery = {
          wantedBy = [ "multi-user.target" ];
          requires = lib.optional hasSources ingestUnit;
          after = [
            "systemd-tmpfiles-setup.service"
          ]
          ++ lib.optional hasSources ingestUnit
          ++ lib.optional (!nginx.enable) "network.target";
          unitConfig.RequiresMountsFor = cfg.dataDir;
          environment =
            appEnvironment
            // (
              if nginx.enable then
                { MANUSCRIPT_UNIX_SOCKET = socket; }
              else
                {
                  MANUSCRIPT_HOST = cfg.host;
                  MANUSCRIPT_PORT = toString cfg.port;
                }
            );
          serviceConfig =
            sandbox
            // {
              ExecStart = "${exe} serve";
              # Ingestion writes a potentially large database; only serving has this cap.
              LimitFSIZE = "64M";
              Restart = "on-failure";
              RootDirectory = webRoot;
              BindReadOnlyPaths = [
                "/nix/store"
                "${dbDir}:${dbMount}"
              ];
              SupplementaryGroups = [ dbGroup ];
              # No StateDirectory, BindPaths or ReadWritePaths: SQLite cannot be
              # changed even by code executing as the service user.
              RestrictAddressFamilies =
                if nginx.enable then
                  [ "AF_UNIX" ]
                else
                  [
                    "AF_INET"
                    "AF_INET6"
                    "AF_UNIX"
                  ];
            }
            // lib.optionalAttrs nginx.enable {
              PrivateNetwork = true;
              IPAddressDeny = "any";
              RuntimeDirectory = "manuscript-discovery";
              RuntimeDirectoryMode = "0750";
            };
        };

        systemd.services.manuscript-discovery-ingest = lib.mkIf hasSources {
          description = "Ingest Manuscript Discovery translations";
          after = [ "systemd-tmpfiles-setup.service" ];
          unitConfig = {
            RequiresMountsFor = [
              cfg.dataDir
              (toString cfg.sourceDir)
            ];
            # Start through the web unit, not independently during serving.
            RefuseManualStart = true;
          };
          environment = appEnvironment;
          serviceConfig = sandbox // {
            Type = "oneshot";
            User = ingestUser;
            Group = dbGroup;
            UMask = "0027";
            RemainAfterExit = false;
            ExecStart = utils.escapeSystemdExecArgs [
              exe
              "ingest"
              (toString cfg.sourceDir)
              "--jobs"
              "2"
            ];
            TimeoutStartSec = "1h";
            RootDirectory = ingestRoot;
            BindReadOnlyPaths = [
              "/nix/store"
              (toString cfg.sourceDir)
            ];
            BindPaths = [ "${dbDir}:${dbMount}" ];
            ReadWritePaths = [ dbMount ];
            PrivateNetwork = true;
            IPAddressDeny = "any";
            RestrictAddressFamilies = [ "AF_UNIX" ];
          };
        };

        networking.firewall.allowedTCPPorts = lib.mkIf cfg.openFirewall (
          if nginx.enable then
            [
              80
              443
            ]
          else
            [ cfg.port ]
        );

        systemd.tmpfiles.rules = [
          # The directories systemd chroots into must belong to root; dataDir itself only needs to be
          # reachable by root, which sets the mounts up. db/ is the one place the app's users write or read.
          "d ${cfg.dataDir} 0750 root root -"
          "d ${webRoot} 0755 root root -"
          "d ${dbDir} 0750 ${if hasSources then ingestUser else user} ${dbGroup} -"
        ]
        ++ lib.optionals hasSources [
          "d ${ingestRoot} 0755 root root -"
        ];
      }

      # With no domain the assertion above explains; do not also trip over a null host name here.
      (lib.mkIf (nginx.enable && nginx.domain != null) {
        # Join the app's group for the socket. Done on nginx's unit (not by adding nginx to the group),
        # because a unit's groups are applied when it restarts, and changing this restarts it.
        systemd.services.nginx.serviceConfig.SupplementaryGroups = [ user ];

        services.nginx = {
          enable = true;
          # Defaults only (mkDefault): they are global nginx settings, so the host may override them.
          recommendedTlsSettings = lib.mkDefault true;
          recommendedGzipSettings = lib.mkDefault true;
          recommendedOptimisation = lib.mkDefault true;

          appendHttpConfig = ''
            # Per-client limits. Previews and PDFs get their own because a render is far dearer than
            # a lookup. Requests for plain text (?format=txt) map to an empty key, which is never counted.
            limit_req_zone $binary_remote_addr zone=md_other:10m rate=${nginx.rateLimit.other};
            limit_req_zone $binary_remote_addr zone=md_preview:10m rate=${nginx.rateLimit.preview};
            map $arg_format $md_pdf_key {
              default $binary_remote_addr;
              txt "";
            }
            limit_req_zone $md_pdf_key zone=md_pdf:10m rate=${nginx.rateLimit.pdf};
            # Global limits
            limit_req_zone $server_name zone=md_global:1m rate=60r/s;
            limit_req_zone $server_name zone=md_preview_global:1m rate=10r/s;
            limit_req_zone $server_name zone=md_pdf_global:1m rate=30r/m;
            limit_conn_zone $server_name zone=md_connections:1m;
          '';

          upstreams.manuscript-discovery = {
            servers."unix:${socket}" = { };
            extraConfig = "keepalive 8;";
          };

          virtualHosts.${nginx.domain} = {
            enableACME = nginx.acme;
            forceSSL = true;
            extraConfig = ''
              add_header Strict-Transport-Security "max-age=31536000" always;
              # Match paths as sent: with the default, //api//translations would match the location for
              # /api/translations and reach the app.
              merge_slashes off;
              client_max_body_size 1k;
              client_header_timeout 10s;
              client_body_timeout 10s;
              send_timeout 30s;
              keepalive_timeout 30s;
              limit_conn md_connections 32;
              limit_conn_status 429;
              limit_req_status 429;
            '';
            locations = lib.genAttrs appPaths (_: toApp) // {
              "= /api/preview" = {
                proxyPass = "http://manuscript-discovery";
                recommendedProxySettings = false;
                extraConfig = ''
                  ${proxy}
                  limit_req zone=md_preview burst=20 nodelay;
                  limit_req zone=md_preview_global burst=10 nodelay;
                '';
              };
              "= /api/render" = {
                proxyPass = "http://manuscript-discovery";
                recommendedProxySettings = false;
                extraConfig = ''
                  ${proxy}
                  limit_req zone=md_pdf burst=5 nodelay;
                  limit_req zone=md_other burst=60 nodelay;
                  limit_req zone=md_pdf_global burst=10 nodelay;
                '';
              };
              # Everything else, whatever the method: not found, without troubling the app. That
              # includes the probes and diagnostics, which are for whoever runs the host.
              "/" = {
                return = "404";
                extraConfig = "limit_req zone=md_other burst=60 nodelay;";
              };
            };
          };
        };

      })
    ]
  );
}
