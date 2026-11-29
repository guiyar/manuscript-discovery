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
  socket = "/run/manuscript-discovery/app.sock";

  # Replace client-supplied forwarding headers. Apply the global limit to each
  # location because nginx does not inherit limit_req when a child defines one.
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

  # Keep this allowlist in sync with app.py (tests/test_nginx_paths.py).
  # Exclude health endpoints. Use + instead of unquoted {n} in nginx patterns;
  # the app validates identifier lengths.
  appPaths = [
    "= /"
    "= /favicon.ico"
    "~ ^/api/translations(/[A-Za-z0-9_.-]+(/outline)?)?$"
    "~ ^/api/preview/[0-9a-f]+/[0-9]+\\.png$"
  ]
  ++ map (file: "= /${file}") nginx.staticFiles;

  toApp = {
    proxyPass = "http://manuscript-discovery";
    recommendedProxySettings = false;
    extraConfig = ''
      ${proxy}
      limit_req zone=md_other burst=60 nodelay;
    '';
  };

  # Mount only dbDir from dataDir into each unit's filesystem root.
  webRoot = "${cfg.dataDir}/web-root";
  ingestRoot = "${cfg.dataDir}/ingest-root";
  dbDir = "${cfg.dataDir}/db";
  dbMount = "/db";
  ingestUnit = "manuscript-discovery-ingest.service";
  hasSources = cfg.sourceDir != null;
  ingestUser = "manuscript-discovery-ingest";
  dbGroup = "manuscript-discovery-db";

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
        Absolute path to a dedicated directory for the database and service roots.
        Its ownership and permissions are managed by tmpfiles.
      '';
    };
    sourceDir = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = ''
        Directory of eBible *_usfx.zip files, ingested before the web service starts.
        Unchanged archives are skipped.
      '';
    };
    settings = lib.mkOption {
      type = lib.types.attrsOf lib.types.str;
      default = { };
      example = {
        max_waiting = "32";
        log_level = "warning";
      };
      description = "Application settings as MANUSCRIPT_<NAME> environment variables (see settings.py).";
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
      enable = lib.mkEnableOption "the nginx reverse proxy with TLS, rate limits and Unix socket access";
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
          description = "Per-client preview rate (burst of 20 requests).";
        };
        pdf = lib.mkOption {
          type = lib.types.strMatching "[0-9]+r/[sm]";
          default = "10r/m";
          description = "Per-client PDF rate (burst of 5 requests). Plain-text exports are excluded.";
        };
        other = lib.mkOption {
          type = lib.types.strMatching "[0-9]+r/[sm]";
          default = "30r/s";
          description = "Per-client rate for other requests (burst of 60 requests).";
        };
      };
      staticFiles = lib.mkOption {
        type = lib.types.listOf (lib.types.strMatching "[A-Za-z0-9_.-]+");
        default = [
          "index.html"
          "styles.css"
        ];
        description = ''
          UI assets to allow through nginx at the site root.
          Include additional files from src/manuscript_discovery/static here.
        '';
      };
      readTimeout = lib.mkOption {
        type = lib.types.str;
        default = "45s";
        description = "Upstream read timeout, allowing for queueing, document preparation and rendering.";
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

        # os.cpu_count() does not account for the unit's CPU quota.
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
        # Separate UIDs also prevent access to the other unit's /proc/<pid>/root.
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
              # Limit generated files without limiting the ingestion database.
              LimitFSIZE = "64M";
              Restart = "on-failure";
              RootDirectory = webRoot;
              BindReadOnlyPaths = [
                "/nix/store"
                "${dbDir}:${dbMount}"
              ];
              SupplementaryGroups = [ dbGroup ];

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
            # Start ingestion through the web unit to avoid concurrent database access.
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
          # Keep the filesystem roots and their parent outside the service users' control.
          "d ${cfg.dataDir} 0750 root root -"
          "d ${webRoot} 0755 root root -"
          "d ${dbDir} 0750 ${if hasSources then ingestUser else user} ${dbGroup} -"
        ]
        ++ lib.optionals hasSources [
          "d ${ingestRoot} 0755 root root -"
        ];
      }

      (lib.mkIf (nginx.enable && nginx.domain != null) {
        # Set group membership on the unit so changes restart nginx.
        systemd.services.nginx.serviceConfig.SupplementaryGroups = [ user ];

        services.nginx = {
          enable = true;
          recommendedTlsSettings = lib.mkDefault true;
          recommendedGzipSettings = lib.mkDefault true;
          recommendedOptimisation = lib.mkDefault true;

          appendHttpConfig = ''
            # An empty limit_req key exempts plain-text exports from the PDF limit.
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
              # Reject repeated slashes rather than normalising them into an allowed route.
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
