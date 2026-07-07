# PRD - Bot Discord de Protection

## Problème initial
"jveux un bot discord pour proteger mon serveur discord"

## Choix utilisateur
- Toutes les fonctions de protection (anti-spam, anti-raid, anti-liens, anti-mentions, badwords, automod, logs, commandes manuelles)
- Pas de dashboard web — bot Discord uniquement avec commandes textuelles
- Code source à héberger par l'utilisateur (self-host)
- Token Discord déjà créé côté utilisateur
- Messages en français

## Architecture
- **Stack** : Python 3.10+ / discord.py 2.4 / dotenv
- **Dossier** : `/app/discord-bot/`
- **Stockage warns** : `warns.json` (local, JSON)
- **Configuration** : `config.json` (modulaire, seuils ajustables)

## Fonctionnalités implémentées (2026-01)
- Anti-spam (X msg / Y sec → mute auto + suppression)
- Anti-raid (X joins / Y sec → lockdown auto ; kick comptes récents)
- Anti-liens (invitations Discord, whitelist domaines)
- Anti-mentions massives (@everyone / @here / N mentions)
- Filtre badwords configurable
- Auto-mod escaladé (warn → mute → kick → ban selon seuils)
- Logs mod dans salon dédié (embeds)
- Rôles/admins immunisés
- 14 commandes : help, ban, kick, mute, unmute, warn, warns, unwarn, clear, lockdown, unlock, slowmode, setlog, status
- Création auto du rôle Muted avec permissions
- Gestion d'erreurs commandes (permissions, arguments)

## Fichiers
```
/app/discord-bot/
├── bot.py              # Bot principal (~600 lignes)
├── config.json         # Réglages modules
├── requirements.txt    # discord.py, python-dotenv
├── .env.example        # Template config
├── .gitignore
└── README.md           # Doc complète FR (install, config, hébergement)
```

## Validation
- Syntax check : OK
- Lint python : OK (0 erreurs)
- Import + chargement 14 commandes : OK

## Backlog / améliorations futures (P2)
- Migration warns → SQLite/MongoDB pour multi-serveur robuste
- Dashboard web React de config
- Commandes slash (application commands)
- Système de captcha à l'arrivée
- Backup automatique des permissions
- Support multi-langue
