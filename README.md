# M4A Timestamp from Mvhd — Original Date

Renomme les fichiers audio/vidéo (M4A, MP4, MOV, MP3, etc.) en ajoutant la **date de création originale** extraite des métadonnées du conteneur MP4 (box `mvhd`/`mdhd` — epoch 1904).

## Fonctionnalités

- ✅ Lit le `creation_time` depuis le box `mvhd` (movie header) ou `mdhd` (media header)
- ✅ Fallback : scanne le payload `mdat` pour trouver un timestamp epoch 1904 valide
- ✅ Format de sortie : `_YYYY MM DD HHhMM` (ex: `_2026 03 27 21h25`)
- ✅ Conserve les espaces dans le nom de fichier original
- ✅ Gestion des collisions (suffixe `_1`, `_2`…)
- ✅ Mode `--dry-run` pour prévisualiser sans renommer
- ✅ Récursif par défaut (option `--no-recursive`)
- ✅ Détection des fichiers déjà renommés (ignore ceux ayant déjà le timestamp)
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
Rue_du_Bout_du_Bois_195.m4a
mars2026.m4a
```

**Après :**
```
Rue_du_Bout_du_Bois_195_2026 12 16 11h13.m4a
mars2026_2026 03 27 21h25.m4a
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