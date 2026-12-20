#!/usr/bin/env bash
# Installe ou met à jour Daily News sur Debian / Ubuntu (LXC, VM ou machine).
# Relançable sans risque : la même commande sert à installer et à mettre à jour.
#
#   sudo ./deploy/install.sh              # installe ou met à jour l'app
#   sudo ./deploy/install.sh --tailscale  # idem, puis installe Tailscale et active « tailscale serve »
#
# Variables facultatives : DN_REPO, DN_BRANCH, DN_DIR.
set -euo pipefail

REPO="${DN_REPO:-https://github.com/Yaduvenqislev/DailyNews.git}"
BRANCH="${DN_BRANCH:-main}"
APP_DIR="${DN_DIR:-/opt/daily-news}"
APP_USER="dailynews"
CONF_DIR="/etc/daily-news"
ENV_FILE="$CONF_DIR/daily-news.env"
UNIT="/etc/systemd/system/daily-news.service"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mErreur :\033[0m %s\n' "$*" >&2; exit 1; }

install_packages() {
  local missing=()
  command -v git >/dev/null || missing+=(git)
  command -v python3 >/dev/null || missing+=(python3)
  python3 -c 'import venv, ensurepip' 2>/dev/null || missing+=(python3-venv)
  [ -e /etc/ssl/certs/ca-certificates.crt ] || missing+=(ca-certificates)
  if [ ${#missing[@]} -gt 0 ]; then
    say "Installation des paquets : ${missing[*]}"
    apt-get update -q
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q "${missing[@]}"
  fi
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
    || die "Python >= 3.11 requis (trouvé : $(python3 --version)). Utilise Debian 12 ou plus récent."
}

fetch_code() {
  if [ -d "$APP_DIR/.git" ]; then
    say "Mise à jour du code dans $APP_DIR ($BRANCH)"
    git -C "$APP_DIR" fetch --quiet origin "$BRANCH"
    git -C "$APP_DIR" checkout --quiet "$BRANCH"
    git -C "$APP_DIR" merge --ff-only --quiet "origin/$BRANCH" \
      || die "Modifications locales dans $APP_DIR : voir « git -C $APP_DIR status ». Pour un feeds.toml propre au serveur, utilise DAILY_NEWS_FEEDS_FILE (voir $ENV_FILE)."
  else
    say "Téléchargement du code dans $APP_DIR"
    git clone --quiet --branch "$BRANCH" "$REPO" "$APP_DIR"
  fi
}

install_python_deps() {
  if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
    say "Création de l'environnement Python"
    python3 -m venv "$APP_DIR/.venv"
  fi
  say "Installation des dépendances Python"
  "$APP_DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$APP_DIR/requirements.txt"
}

install_service() {
  id -u "$APP_USER" >/dev/null 2>&1 \
    || useradd --system --home-dir /var/lib/daily-news --no-create-home --shell /usr/sbin/nologin "$APP_USER"
  install -d -m 0755 "$CONF_DIR"
  if [ ! -f "$ENV_FILE" ]; then
    install -m 0644 "$APP_DIR/deploy/daily-news.env.example" "$ENV_FILE"
    say "Configuration créée : $ENV_FILE"
  fi
  install -m 0644 "$APP_DIR/deploy/daily-news.service" "$UNIT"
  systemctl daemon-reload
  systemctl enable --quiet daily-news
  say "(Re)démarrage du service"
  systemctl restart daily-news
}

app_port() {
  local port
  port=$(sed -n 's/^DAILY_NEWS_PORT=//p' "$ENV_FILE" 2>/dev/null | tail -n1)
  echo "${port:-8000}"
}

check_health() {
  local port url
  port=$(app_port)
  url="http://127.0.0.1:$port/api/health"
  for _ in $(seq 1 20); do
    if python3 -c "import urllib.request,sys; urllib.request.urlopen(sys.argv[1], timeout=2)" "$url" 2>/dev/null; then
      say "Daily News répond sur le port $port"
      return 0
    fi
    sleep 1
  done
  die "Le service ne répond pas. Journal : journalctl -u daily-news -n 50"
}

setup_tailscale() {
  if ! command -v tailscale >/dev/null; then
    [ -e /dev/net/tun ] || die "/dev/net/tun absent : ajoute-le au conteneur (voir docs/deploiement-proxmox.md, étape 2)."
    say "Installation de Tailscale"
    command -v curl >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q curl
    curl -fsSL https://tailscale.com/install.sh | sh
  fi
  if ! tailscale status >/dev/null 2>&1; then
    say "Connexion au tailnet : ouvre le lien affiché pour autoriser cette machine"
    tailscale up --hostname daily-news
  fi
  say "Publication HTTPS sur le tailnet (tailscale serve)"
  tailscale serve --bg "$(app_port)"
  tailscale serve status || true
}

main() {
  [ "$(id -u)" -eq 0 ] || die "À lancer en root (sudo)."
  command -v systemctl >/dev/null || die "systemd introuvable."
  local with_tailscale=0
  for arg in "$@"; do
    case "$arg" in
      --tailscale) with_tailscale=1 ;;
      -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
      *) die "Option inconnue : $arg" ;;
    esac
  done

  install_packages
  fetch_code
  install_python_deps
  install_service
  check_health
  [ "$with_tailscale" -eq 1 ] && setup_tailscale
  say "Terminé."
}

# Tout le script est lu avant de s'exécuter, ce qui permet à « git merge » de le mettre à jour en cours de route.
main "$@"
