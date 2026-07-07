# Bot Discord de Protection

Bot Discord complet **anti-raid / anti-spam / auto-modération** — code source à héberger sur **Render** (ou ailleurs).

## Fonctionnalités

- **Anti-spam** : détecte X messages en Y secondes → suppression + mute automatique
- **Anti-raid** : détecte les vagues de joins → **lockdown automatique** du serveur, + kick des comptes trop récents
- **Anti-liens / anti-invitations** : bloque les invitations Discord (whitelist configurable)
- **Anti-mentions massives** : bloque abus de `@everyone`, `@here` et mentions multiples
- **Filtre de mots interdits** (badwords) configurable
- **Auto-modération escaladée** : warn → mute → kick → ban (seuils configurables)
- **Logs de modération** dans un salon dédié
- **Statut d'activité rotatif** (change toutes les 45 secondes — 12 messages créatifs)
- **Commandes manuelles** : `+ban`, `+kick`, `+mute`, `+unmute`, `+warn`, `+warns`, `+unwarn`, `+clear`, `+lockdown`, `+unlock`, `+slowmode`, `+setlog`, `+status`, `+help`
- Rôles / admins **immunisés** de l'auto-modération

**Préfixe par défaut : `+`**

---

## 🚀 Déploiement sur Render (recommandé, gratuit 24/7)

### 1. Préparer ton bot Discord
- Va sur https://discord.com/developers/applications → ton app → **Bot**
- Active ces **Privileged Gateway Intents** :
  - ✅ `SERVER MEMBERS INTENT`
  - ✅ `MESSAGE CONTENT INTENT`
- Copie ton **token** (bouton `Reset Token`)

### 2. Pousser le code sur GitHub
- Crée un repo GitHub (privé de préférence)
- Push le contenu du dossier `discord-bot/` dedans

### 3. Créer le service sur Render
1. Va sur https://render.com et connecte ton compte GitHub
2. Clique **New +** → **Background Worker**
3. Sélectionne ton repo
4. Configure :
   - **Name** : `discord-protection-bot`
   - **Runtime** : `Python 3`
   - **Build Command** : `pip install -r requirements.txt`
   - **Start Command** : `python bot.py`
   - **Instance Type** : `Free`
5. **Environment Variables** (bouton "Advanced") :
   - `DISCORD_TOKEN` = *ton token*
   - `PREFIX` = `+`
   - `MOD_LOG_CHANNEL_ID` = `0` (ou l'ID de ton salon logs)
   - `MUTE_ROLE_NAME` = `Muted`
6. Clique **Create Background Worker**

Render détectera automatiquement le fichier `render.yaml` si tu préfères l'auto-config.

### 4. Vérifier
Dans l'onglet **Logs** de Render, tu dois voir :
```
Bot connecté en tant que TonBot#1234
```

### 5. Inviter le bot sur ton serveur
Dans le Discord Developer Portal → **OAuth2 → URL Generator** :
- Scopes : `bot`
- Permissions : `Administrator` (recommandé) OU :  
  Manage Messages, Kick Members, Ban Members, Manage Roles, Manage Channels, View Channels, Send Messages, Read Message History

Colle l'URL générée dans ton navigateur → invite le bot.

⚠️ **Note Render Free** : le worker gratuit s'arrête après **90 jours d'inactivité de compte** ; ping ton dashboard Render de temps en temps, ou passe en payant ($7/mois) pour du vrai 24/7 illimité.

---

## Développement local

```bash
cd discord-bot
pip install -r requirements.txt
cp .env.example .env    # puis colle ton token dans .env
python bot.py
```

---

## Configuration (`config.json`)

Édite `config.json` pour :
- Ajuster les seuils anti-spam / anti-raid
- Ajouter tes mots interdits dans `badwords.words`
- Définir les rôles immunisés dans `immune_role_names` (ex: `["Admin", "Modo"]`)
- Activer / désactiver chaque module

---

## Utilisation (commandes)

```
+help                     → liste des commandes
+status                   → état de la protection
+config                   → afficher toute la config
+config help              → aide complète sur +config
+warn @user il spam
+mute @user 600 raison    → mute 10 min
+unmute @user
+kick @user raison
+ban @user raison
+warns @user              → historique des warns
+unwarn @user             → reset warns
+clear 50                 → purge 50 messages
+lockdown 300             → verrouille tout le serveur 5 min
+unlock
+slowmode 5               → mode lent 5s
+setlog #mod-logs
```

### Configuration en direct depuis Discord

Toute la config peut être modifiée sans toucher aux fichiers, via `+config` :

```
+config                              → vue d'ensemble
+config help                         → liste complète des sous-commandes

# Anti-spam
+config antispam on                  → activer / désactiver
+config antispam max 6               → max messages
+config antispam interval 5          → intervalle en secondes
+config antispam punish mute         → mute | kick | ban
+config antispam duration 600        → durée du mute auto

# Anti-raid
+config antiraid on
+config antiraid maxjoins 5
+config antiraid interval 10
+config antiraid lockdown 300
+config antiraid newaccount 7        → kick comptes < 7 jours

# Anti-liens
+config antilinks on
+config antilinks invites on         → bloquer discord.gg
+config antilinks alllinks off       → bloquer tous les liens
+config antilinks whitelist add youtube.com
+config antilinks whitelist remove tenor.com
+config antilinks whitelist list

# Anti-mentions
+config antimentions on
+config antimentions max 5
+config antimentions everyone on

# Badwords
+config badwords on
+config badwords add motinterdit     → (le message est supprimé)
+config badwords remove motinterdit
+config badwords list                → envoyé en DM
+config badwords clear               → vider la liste

# Auto-mod escalade (nb de warns)
+config automod mute 3               → mute auto à 3 warns
+config automod kick 5
+config automod ban 7

# Rôles immunisés
+config immune add Admin
+config immune remove Modo
+config immune list

# Divers
+config reset                        → restaure la config par défaut
```

Toutes les modifications sont **sauvegardées automatiquement** dans `config.json`.

> ⚠️ **Note importante hébergement Render** : le système de fichiers de Render est **éphémère**. Les modifications faites via `+config` ou `+warn` sont sauvegardées sur disque mais **seront perdues à chaque redéploiement / redémarrage** du service.  
> Solutions pour de la persistance permanente :
> - **Render Disk** (payant, $1/mois pour 1GB) : dans le dashboard Render → Disks → ajoute un disque monté sur le dossier du bot
> - Committer manuellement les changements de `config.json` dans ton repo GitHub
> - Migrer vers une base de données externe (MongoDB Atlas gratuit, SQLite sur disque persistant, etc.)

Le bot :
- Crée automatiquement un rôle `Muted` avec les bonnes permissions
- Log toutes les actions dans le salon `mod-logs` (ou celui défini par `+setlog`)
- Applique l'escalade automatique quand un membre accumule des warns
- Change son statut d'activité toutes les 45s (12 messages qui tournent)

---

## Structure des fichiers

```
discord-bot/
├── bot.py              # Code principal
├── config.json         # Réglages modules (seuils, badwords, etc.)
├── warns.json          # Stockage des warns (auto-généré)
├── requirements.txt    # Dépendances Python
├── runtime.txt         # Version Python pour Render
├── render.yaml         # Config déploiement Render
├── Procfile            # Alternative Heroku/Railway
├── .env.example
├── .gitignore
└── .env                # (à créer localement, non commité)
```

---

## Autres hébergeurs

- **Railway** / **Fly.io** : `Procfile` déjà fourni, marche direct
- **VPS** avec `systemd` :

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

---

## Sécurité

- **Ne partage jamais** ton token, ne le commit pas (le `.gitignore` protège déjà `.env`)
- Sur Render, le token est stocké dans les **Environment Variables** (chiffré)
- Le rôle du bot doit être **au-dessus** des rôles à modérer
- Pour multi-serveur avec persistance forte des warns, migre vers SQLite / MongoDB
