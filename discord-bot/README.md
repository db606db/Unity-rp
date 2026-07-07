# Bot Discord de Protection

Bot Discord complet **anti-raid / anti-spam / auto-modération** — code source à héberger toi-même.

## Fonctionnalités

- **Anti-spam** : détecte X messages en Y secondes → suppression + mute automatique
- **Anti-raid** : détecte les vagues de joins → **lockdown automatique** du serveur, + kick des comptes trop récents
- **Anti-liens / anti-invitations** : bloque les invitations Discord (whitelist configurable)
- **Anti-mentions massives** : bloque abus de `@everyone`, `@here` et mentions multiples
- **Filtre de mots interdits** (badwords) configurable
- **Auto-modération escaladée** : warn → mute → kick → ban (seuils configurables)
- **Logs de modération** dans un salon dédié
- **Commandes manuelles** : `!ban`, `!kick`, `!mute`, `!unmute`, `!warn`, `!warns`, `!unwarn`, `!clear`, `!lockdown`, `!unlock`, `!slowmode`, `!setlog`, `!status`, `!help`
- Rôles / admins **immunisés** de l'auto-modération

---

## Installation

### 1. Prérequis
- Python **3.10+**
- Un bot Discord créé sur https://discord.com/developers/applications
- Activer les **Privileged Gateway Intents** :
  - ✅ `SERVER MEMBERS INTENT`
  - ✅ `MESSAGE CONTENT INTENT`

### 2. Installer les dépendances

```bash
cd discord-bot
pip install -r requirements.txt
```

### 3. Configurer

```bash
cp .env.example .env
```

Édite `.env` et colle ton token :

```
DISCORD_TOKEN=ton_token_ici
PREFIX=!
MOD_LOG_CHANNEL_ID=0        # (optionnel) ID du salon de logs
MUTE_ROLE_NAME=Muted
```

### 4. (Optionnel) Personnaliser `config.json`

Édite `config.json` pour :
- Ajuster les seuils anti-spam / anti-raid
- Ajouter tes mots interdits dans `badwords.words`
- Définir les rôles immunisés dans `immune_role_names` (ex: `["Admin", "Modo"]`)
- Activer / désactiver chaque module

### 5. Inviter le bot

Génère un lien d'invitation dans l'onglet **OAuth2 → URL Generator** avec :
- Scopes : `bot`
- Permissions : `Administrator` (recommandé) OU :
  - Manage Messages, Kick Members, Ban Members, Manage Roles, Manage Channels, View Channels, Send Messages, Read Message History

### 6. Lancer le bot

```bash
python bot.py
```

Le bot doit afficher :
```
Bot connecté en tant que MonBot#1234
```

---

## Utilisation

Une fois en ligne, tape dans un salon :

```
!help          → liste des commandes
!status        → état de la protection
!warn @user il spam
!mute @user 600 raison
!clear 50
!lockdown 300  → verrouille tout le serveur 5 min
```

Le bot va :
- Créer automatiquement un rôle `Muted` avec les bonnes permissions
- Logger toutes les actions dans le salon `mod-logs` (ou celui défini par `!setlog`)
- Appliquer l'escalade automatique quand un membre accumule des warns

---

## Structure des fichiers

```
discord-bot/
├── bot.py              # Code principal
├── config.json         # Réglages modules (seuils, badwords, etc.)
├── warns.json          # Stockage des warns (auto-généré)
├── requirements.txt
├── .env.example
└── .env                # (à créer, non commité)
```

---

## Hébergement 24/7

Options gratuites/payantes pour laisser le bot en ligne :
- **Railway.app** / **Render.com** / **Fly.io** (worker Python)
- **VPS** (OVH, Hetzner, Contabo) + `systemd` ou `pm2` avec `python bot.py`
- **Replit** (moins recommandé pour un bot 24/7)

Exemple `systemd` (`/etc/systemd/system/discord-bot.service`) :

```ini
[Unit]
Description=Discord Protection Bot
After=network.target

[Service]
WorkingDirectory=/chemin/vers/discord-bot
ExecStart=/usr/bin/python3 bot.py
Restart=always
User=ubuntu

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now discord-bot
```

---

## Notes de sécurité

- **Ne partage jamais** ton token, ne le pousse pas sur GitHub (le `.env` est déjà exclu).
- Le rôle du bot doit être **au-dessus** des rôles à modérer (sinon il ne pourra ni kick ni ban).
- Le stockage des warns est local (`warns.json`). Pour du multi-serveur avec persistance forte, tu peux migrer vers SQLite ou MongoDB.
