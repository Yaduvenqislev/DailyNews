# Déployer Daily News sur Proxmox, accessible via Tailscale

Objectif : faire tourner Daily News en permanence dans un petit conteneur LXC Debian, et l'ouvrir
depuis le téléphone ou le laptop via le tailnet, en HTTPS, à une adresse du type
`https://daily-news.<ton-tailnet>.ts.net`. Rien n'est exposé sur Internet.

```
Téléphone / laptop ──(Tailscale, HTTPS)──▶ LXC « daily-news »
                                            ├─ tailscale serve :443 ──▶ 127.0.0.1:8000
                                            └─ service systemd daily-news (uvicorn)
                                                └─ /var/lib/daily-news/daily_news.db
```

Ressources : 1 cœur, 512 Mo de RAM et 4 Go de disque suffisent largement (l'app consomme
quelques dizaines de Mo).

## 1. Créer le conteneur

Dans l'interface Proxmox : **Create CT**.

| Onglet | Réglage |
|---|---|
| General | Hostname `daily-news`, **Unprivileged container** coché, **Nesting** coché, mot de passe root |
| Template | `debian-12-standard` ou `debian-13-standard` (Python 3.11 ou plus, requis) |
| Disks | 4 Go |
| CPU / Memory | 1 cœur, 512 Mo, swap 512 Mo |
| Network | `vmbr0`, IPv4 en DHCP (ou une IP fixe) |

Si le modèle Debian n'apparaît pas : *local → CT Templates → Templates*, puis télécharge
`debian-12-standard`.

Ne démarre pas encore le conteneur.

## 2. Donner accès à /dev/net/tun (pour Tailscale)

Un conteneur non privilégié n'a pas accès au périphérique réseau dont Tailscale a besoin. Deux
façons de l'ajouter, au choix :

- **Interface (Proxmox 8.1 et plus)** : conteneur → *Resources → Add → Device Passthrough*,
  chemin `/dev/net/tun`.
- **Fichier** : sur l'hôte Proxmox (shell du nœud), en remplaçant `<ID>` par le numéro du
  conteneur :

  ```bash
  cat >> /etc/pve/lxc/<ID>.conf <<'CONF'
  lxc.cgroup2.devices.allow: c 10:200 rwm
  lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file
  CONF
  ```

Démarre ensuite le conteneur, et coche *Options → Start at boot* pour qu'il redémarre avec l'hôte.

## 3. Installer l'application

Dans la console du conteneur (connecté en root) :

```bash
apt update && apt install -y git
git clone https://github.com/Yaduvenqislev/DailyNews.git /opt/daily-news
/opt/daily-news/deploy/install.sh --tailscale
```

Le script :

1. installe Python et ses outils s'il en manque, et vérifie Python ≥ 3.11 ;
2. crée un environnement Python dans `/opt/daily-news/.venv` et installe les dépendances ;
3. crée l'utilisateur système `dailynews`, la configuration `/etc/daily-news/daily-news.env` et
   le service `daily-news`, démarré au boot ;
4. vérifie que l'app répond ;
5. avec `--tailscale` : installe Tailscale, affiche un **lien de connexion** à ouvrir pour
   autoriser la machine dans ton tailnet, puis active `tailscale serve`.

> Si `tailscale serve` signale que HTTPS n'est pas activé : dans la
> [console d'administration Tailscale](https://login.tailscale.com/admin/dns), active
> **MagicDNS** et **HTTPS Certificates**, puis relance `tailscale serve --bg 8000`.

Le premier chargement de la page peut prendre quelques secondes, le temps que Tailscale obtienne
le certificat.

## 4. Ouvrir l'app sur tes appareils

Sur chaque appareil connecté au tailnet, ouvre `https://daily-news.<ton-tailnet>.ts.net`
(le nom exact s'affiche avec `tailscale serve status`, ou dans la liste des machines de la
console Tailscale).

**L'ajouter à l'écran d'accueil du téléphone** (elle s'ouvre alors en plein écran, avec son icône) :

- Android (Chrome) : menu ⋮ → *Ajouter à l'écran d'accueil* / *Installer l'application*.
- iPhone (Safari) : bouton Partager → *Sur l'écran d'accueil*.

## Mettre à jour

Après une fusion sur `main`, dans le conteneur :

```bash
/opt/daily-news/deploy/install.sh
```

Il récupère la dernière version, met à jour les dépendances et redémarre le service. Les articles
et archives (dans `/var/lib/daily-news`) sont conservés.

## Configuration

Fichier `/etc/daily-news/daily-news.env` (jamais écrasé par les mises à jour), puis
`systemctl restart daily-news` :

| Variable | Défaut | Rôle |
|---|---|---|
| `DAILY_NEWS_HOST` | `127.0.0.1` | `127.0.0.1` = joignable seulement via `tailscale serve`. `0.0.0.0` = aussi en HTTP sur le réseau local (`http://<ip-du-conteneur>:8000`) |
| `DAILY_NEWS_PORT` | `8000` | Port local de l'app (penser à relancer `tailscale serve --bg <port>` s'il change) |
| `DAILY_NEWS_DATA_DIR` | `/var/lib/daily-news` | Base SQLite |
| `DAILY_NEWS_FEEDS_FILE` | `feeds.toml` du dépôt | Voir ci-dessous |

**Flux RSS** : par défaut, le serveur utilise le `feeds.toml` du dépôt, donc les flux ajoutés
dans le dépôt arrivent à chaque mise à jour. Pour gérer des flux propres au serveur sans bloquer
les mises à jour, copie le fichier hors du dépôt et pointe la variable dessus :

```bash
cp /opt/daily-news/feeds.toml /etc/daily-news/feeds.toml
echo 'DAILY_NEWS_FEEDS_FILE=/etc/daily-news/feeds.toml' >> /etc/daily-news/daily-news.env
systemctl restart daily-news
```

Ne modifie pas directement `/opt/daily-news/feeds.toml` : la mise à jour s'arrêterait sur ces
modifications locales.

## Commandes utiles

```bash
systemctl status daily-news          # état du service
journalctl -u daily-news -f          # journal en direct (actualisations, erreurs de flux)
systemctl restart daily-news         # redémarrer
tailscale status                     # appareils du tailnet
tailscale serve status               # adresse HTTPS publiée
tailscale serve reset                # retirer la publication HTTPS
```

**Sauvegarde** : la base tient dans `/var/lib/daily-news/daily_news.db`. Une sauvegarde
Proxmox (vzdump) du conteneur suffit à tout garder, archives comprises.

## Dépannage

| Symptôme | Piste |
|---|---|
| `tailscale up` échoue, `/dev/net/tun` introuvable | Étape 2 non faite, ou conteneur pas redémarré depuis |
| La page ne charge pas depuis le téléphone | Le téléphone est-il connecté à Tailscale ? `tailscale serve status` affiche-t-il bien l'adresse ? |
| `Python >= 3.11 requis` | Le modèle est trop ancien : recrée le conteneur avec Debian 12 ou 13 |
| Service en échec | `journalctl -u daily-news -n 50` |
| Mise à jour bloquée sur « Modifications locales » | `git -C /opt/daily-news status`, puis `git -C /opt/daily-news checkout -- <fichier>` après avoir mis tes réglages dans `/etc/daily-news` |
