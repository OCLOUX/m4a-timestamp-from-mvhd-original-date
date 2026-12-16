# M4A Timestamp from Mvhd - find Original Date

Renomme les fichiers audio/vidéo (M4A, MP4, MOV, MP3, etc.) en ajoutant la **date de création originale** extraite des métadonnées du conteneur MP4 (box `mvhd`/`mdhd` — epoch 1904).

## À propos

Ce script a été développé pour extraire la **date de création d'origine** des fichiers audio/vidéo au format MP4/M4A/MOV. Contrairement aux dates de fichier système (création/modification OS) qui changent lors des copies, la date stockée dans le conteneur MP4 (box `mvhd` Movie Header) reste intacte et reflète la véritable date d'enregistrement.

> **Source :** Développé dans le cadre des outils partagés sur [www.cloux.net](https://www.cloux.net)

## Fonctionnalités

- ✅ Lit le `creation_time` depuis le box `mvhd` (movie header) ou `mdhd` (media header)
- ✅ Fallback : scanne le payload `mdat` pour trouver un timestamp epoch 1904 valide
- ✅ Format de sortie : `YYYY MM DD HHhMM` + nom original (ex: `2026 03 27 21h25 fichier 1.m4a`)
- ✅ Conserve les espaces dans le nom de fichier original
- ✅ Gestion des collisions (suffixe `_1`, `_2`…)
- ✅ Mode `--dry-run` pour prévisualiser sans renommer
- ✅ Récursif par défaut (option `--no-recursive`)
- ✅ Détection des fichiers déjà renommés (ignore ceux ayant déjà le timestamp en préfixe)
- ✅ Encodage robuste pour noms de fichiers avec caractères spéciaux

## Installation

```bash
# Copier le script où vous voulez
curl -O https://raw.githubusercontent.com/OCLOUX/m4a-timestamp-from-mvhd-original-date/main/rename_audio_by_timestamp.py
# Ou cloner le repo
git clone https://github.com/OCLOUX/m4a-timestamp-from-mvhd-original-date.git
```

## Usage

```bash
# Aperçu (dry-run) sur un dossier
python rename_audio_by_timestamp.py "c:/tmp" --dry-run

# Renommage réel
python rename_audio_by_timestamp.py "c:/tmp"

# Non récursif (dossier courant seulement)
python rename_audio_by_timestamp.py "c:/tmp" --no-recursive

# Aide
python rename_audio_by_timestamp.py --help
```

## Exemple

**Avant :**
```
fichier 1.m4a
fichier 2.m4a
```

**Après :**
```
2026 12 16 11h13 fichier 1.m4a
2026 03 27 21h25 fichier 2.m4a
```

## Schéma de fonctionnement

```mermaid
flowchart TD
    A[Fichier audio MP4/M4A/MOV] --> B{Parser boxes MP4}
    B --> C[Box mvhd<br/>Movie Header]
    C --> D{creation_time<br/>epoch 1904 ?}
    D -->|Oui| E[Convertir epoch 1904 → UTC]
    D -->|Non| F[Box mdhd<br/>Media Header]
    F --> G{creation_time<br/>epoch 1904 ?}
    G -->|Oui| E
    G -->|Non| H[Box mdat<br/>Media Data]
    H --> I[Scanner payload<br/>32-bit big-endian]
    I --> J{Valide epoch 1904<br/>3.5B - 4.2B ?}
    J -->|Oui| E
    J -->|Non| K[❌ Aucun timestamp trouvé]
    E --> L[Format YYYY MM DD HHhMM]
    L --> M[Renommer : timestamp + nom_original.ext]
    M --> N{Collision ?}
    N -->|Oui| O[Ajouter _1, _2...]
    N -->|Non| P[✅ Fini]
```

## Prérequis

- Python 3.7+
- Aucune dépendance externe (stdlib uniquement)

## Fonctionnement technique

Le script parse la structure MP4 (ISO Base Media File Format) :

1. **`mvhd` (Movie Header Box)** → `creation_time` (priorité 1)
2. **`mdhd` (Media Header Box)** → `creation_time` par piste (priorité 2)
3. **`mdat` payload** → scan d'entiers 32-bit big-endian dans la plage epoch 1904 valide (fallback)

L'époque Mac (1er janvier 1904) est convertie en UTC : `unix_ts = epoch1904 - 2082844800`.

## Licence

MIT License — voir [LICENSE](LICENSE).
