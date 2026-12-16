#!/usr/bin/env python3
"""
Renomme les fichiers audio/vidéo (MP4/M4A/MOV) en ajoutant le premier timestamp
epoch 1904 trouvé dans le conteneur (mvhd/mdhd) ou dans le flux mdat.

Usage:
    python rename_audio_by_timestamp.py [dossier] [--dry-run]
    python rename_audio_by_timestamp.py --help
"""

import argparse
import re
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple


# Différence entre l'époque Mac (1er jan 1904) et Unix (1er jan 1970)
# 66 ans = 2082844800 secondes (en comptant les années bissextiles)
MAC_EPOCH_TO_UNIX = 2082844800

# Plage valide pour un timestamp epoch 1904 (années ~2000-2040)
MIN_EPOCH_1904 = 3_500_000_000
MAX_EPOCH_1904 = 4_200_000_000

# Extensions supportées
AUDIO_EXTENSIONS = {".m4a", ".mp4", ".mov", ".mp3", ".m4v", ".3gp", ".3g2"}


def epoch1904_to_datetime(epoch1904: int) -> datetime:
    """Convertit un timestamp epoch 1904 en datetime UTC."""
    unix_ts = epoch1904 - MAC_EPOCH_TO_UNIX
    return datetime.fromtimestamp(unix_ts, timezone.utc)


def format_timestamp(dt: datetime) -> str:
    """Formate le datetime en _YYYY MM DD HHhMM."""
    return dt.strftime("_%Y %m %d %Hh%M")


# Pattern pour détecter un timestamp déjà présent dans le nom: _YYYY MM DD HHhMM
TIMESTAMP_PATTERN = re.compile(r"_\d{4} \d{2} \d{2} \d{2}h\d{2}$")


def has_timestamp_suffix(stem: str) -> bool:
    """Vérifie si le nom de fichier (sans extension) se termine déjà par _YYYY MM DD HH-MM-SS."""
    return bool(TIMESTAMP_PATTERN.search(stem))


def read_u32_be(data: bytes, offset: int) -> int:
    """Lit un entier 32 bits big-endian."""
    return struct.unpack(">I", data[offset:offset+4])[0]


def read_u64_be(data: bytes, offset: int) -> int:
    """Lit un entier 64 bits big-endian."""
    return struct.unpack(">Q", data[offset:offset+8])[0]


def parse_mp4_boxes(data: bytes, start: int, end: int) -> list[tuple[str, int, int, int]]:
    """
    Parse les boxes MP4 récursivement.
    Retourne une liste de (box_type, offset, header_size, box_size).
    """
    boxes = []
    pos = start
    while pos + 8 <= end:
        size = read_u32_be(data, pos)
        box_type = data[pos+4:pos+8].decode("ascii", errors="replace")

        if size == 1:
            # Extended size (64-bit)
            if pos + 16 > end:
                break
            size = read_u64_be(data, pos + 8)
            header_size = 16
        else:
            header_size = 8

        if size == 0:
            # Box étendue jusqu'à la fin
            size = end - pos

        boxes.append((box_type, pos, header_size, size))
        pos += size

    return boxes


def find_creation_time_in_moov(data: bytes, moov_offset: int, moov_size: int) -> Optional[int]:
    """Cherche creation_time dans mvhd et mdhd à l'intérieur du moov."""
    boxes = parse_mp4_boxes(data, moov_offset + 8, moov_offset + moov_size)

    # D'abord chercher mvhd (movie header)
    for box_type, box_pos, header_size, box_size in boxes:
        if box_type == "mvhd":
            mvhd_data = data[box_pos + header_size: box_pos + box_size]
            if len(mvhd_data) >= 20:
                version = mvhd_data[0]
                if version == 0:
                    creation_time = read_u32_be(mvhd_data, 4)
                    if MIN_EPOCH_1904 <= creation_time <= MAX_EPOCH_1904:
                        return creation_time
                elif version == 1:
                    creation_time = read_u64_be(mvhd_data, 4)
                    if MIN_EPOCH_1904 <= creation_time <= MAX_EPOCH_1904:
                        return creation_time

    # Ensuite chercher mdhd (media header) dans les tracks
    for box_type, box_pos, header_size, box_size in boxes:
        if box_type == "trak":
            # Parser récursivement le trak
            trak_boxes = parse_mp4_boxes(data, box_pos + header_size, box_pos + box_size)
            for t_box_type, t_box_pos, t_header_size, t_box_size in trak_boxes:
                if t_box_type == "mdia":
                    mdia_boxes = parse_mp4_boxes(data, t_box_pos + t_header_size, t_box_pos + t_box_size)
                    for m_box_type, m_box_pos, m_header_size, m_box_size in mdia_boxes:
                        if m_box_type == "mdhd":
                            mdhd_data = data[m_box_pos + m_header_size: m_box_pos + m_box_size]
                            if len(mdhd_data) >= 20:
                                version = mdhd_data[0]
                                if version == 0:
                                    creation_time = read_u32_be(mdhd_data, 4)
                                    if MIN_EPOCH_1904 <= creation_time <= MAX_EPOCH_1904:
                                        return creation_time
                                elif version == 1:
                                    creation_time = read_u64_be(mdhd_data, 4)
                                    if MIN_EPOCH_1904 <= creation_time <= MAX_EPOCH_1904:
                                        return creation_time

    return None


def find_timestamp_in_mdat(data: bytes, mdat_offset: int, mdat_size: int) -> Optional[int]:
    """
    Scanne le payload mdat pour trouver le premier entier 32-bit big-endian
    dans la plage epoch 1904 valide.
    """
    # Limiter le scan aux premiers 1 Mo pour la performance
    scan_limit = min(mdat_size, 1_048_576)
    payload_start = mdat_offset
    payload_end = mdat_offset + scan_limit

    # Aligner sur 4 octets
    start = payload_start
    while start + 4 <= payload_end:
        val = read_u32_be(data, start)
        if MIN_EPOCH_1904 <= val <= MAX_EPOCH_1904:
            return val
        start += 4

    return None


def extract_first_timestamp(filepath: Path) -> Optional[int]:
    """
    Extrait le premier timestamp epoch 1904 valide d'un fichier MP4/M4A/MOV.
    Ordre de priorité :
    1. mvhd creation_time (movie header)
    2. mdhd creation_time (media header, première track)
    3. Scan mdat payload
    """
    try:
        with open(filepath, "rb") as f:
            data = f.read()
    except (OSError, PermissionError) as e:
        print(f"  ! Erreur lecture {filepath.name}: {e}", file=sys.stderr)
        return None

    if len(data) < 8:
        return None

    # Parser les boxes de premier niveau
    boxes = parse_mp4_boxes(data, 0, len(data))

    moov_offset = None
    moov_size = 0
    mdat_offset = None
    mdat_size = 0

    for box_type, box_pos, header_size, box_size in boxes:
        if box_type == "moov":
            moov_offset = box_pos
            moov_size = box_size
        elif box_type == "mdat":
            mdat_offset = box_pos + header_size
            mdat_size = box_size - header_size

    # 1. Essayer mvhd/mdhd dans moov
    if moov_offset is not None:
        creation_time = find_creation_time_in_moov(data, moov_offset, moov_size)
        if creation_time is not None:
            return creation_time

    # 2. Scanner mdat en fallback
    if mdat_offset is not None and mdat_size > 0:
        creation_time = find_timestamp_in_mdat(data, mdat_offset, mdat_size)
        if creation_time is not None:
            return creation_time

    return None


def get_unique_filename(directory: Path, base_name: str, extension: str, existing: set[Path]) -> Path:
    """Génère un nom de fichier unique en ajoutant _1, _2, etc. si nécessaire."""
    candidate = directory / f"{base_name}{extension}"
    if candidate not in existing and not candidate.exists():
        return candidate

    counter = 1
    while True:
        candidate = directory / f"{base_name}_{counter}{extension}"
        if candidate not in existing and not candidate.exists():
            return candidate
        counter += 1


def process_directory(root_dir: Path, dry_run: bool, recursive: bool) -> Tuple[int, int]:
    """
    Traite tous les fichiers audio dans le dossier.
    Retourne (renommés, erreurs).
    """
    pattern = "**/*" if recursive else "*"
    renamed_count = 0
    error_count = 0
    existing_files = set(root_dir.rglob("*") if recursive else root_dir.glob("*"))

    for filepath in root_dir.glob(pattern):
        if not filepath.is_file():
            continue
        if filepath.suffix.lower() not in AUDIO_EXTENSIONS:
            continue

        try:
            rel_path = str(filepath.relative_to(root_dir))
            safe_path = rel_path.encode(sys.stdout.encoding or 'utf-8', errors='replace').decode(sys.stdout.encoding or 'utf-8')
            print(f"Traitement: {safe_path}")
        except Exception:
            safe_name = filepath.name.encode(sys.stdout.encoding or 'utf-8', errors='replace').decode(sys.stdout.encoding or 'utf-8')
            print(f"Traitement: {safe_name} (chemin avec caracteres speciaux)")

        # Vérifier si le fichier a déjà un timestamp dans son nom
        if has_timestamp_suffix(filepath.stem):
            print(f"  -> Deja au bon format (timestamp detecte dans le nom)")
            continue

        epoch1904 = extract_first_timestamp(filepath)
        if epoch1904 is None:
            print(f"  ! Aucun timestamp epoch 1904 valide trouve")
            error_count += 1
            continue

        dt = epoch1904_to_datetime(epoch1904)
        timestamp_str = format_timestamp(dt)

        # Construire le nouveau nom (garder les espaces, ajouter timestamp)
        stem = filepath.stem
        suffix = filepath.suffix
        new_stem = f"{stem}{timestamp_str}"
        new_path = get_unique_filename(filepath.parent, new_stem, suffix, existing_files)

        def safe_print(s: str) -> str:
            enc = sys.stdout.encoding or 'utf-8'
            return s.encode(enc, errors='replace').decode(enc)

        try:
            rel_old = str(filepath.relative_to(root_dir))
            rel_new = str(new_path.relative_to(root_dir))
            print(f"  -> {safe_print(rel_old)}")
            print(f"     {safe_print(rel_new)}")
        except Exception:
            print(f"  -> {safe_print(filepath.name)}")
            print(f"     {safe_print(new_path.name)}")

        if not dry_run:
            try:
                filepath.rename(new_path)
                existing_files.add(new_path)
                existing_files.discard(filepath)
                renamed_count += 1
                print(f"  OK Renomme")
            except OSError as e:
                print(f"  ERREUR renommage: {e}", file=sys.stderr)
                error_count += 1
        else:
            print(f"  (dry-run)")
            renamed_count += 1

    return renamed_count, error_count


def main():
    parser = argparse.ArgumentParser(
        description="Renomme les fichiers audio/vidéo en ajoutant le timestamp epoch 1904 trouvé dans le fichier.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples:
  python rename_audio_by_timestamp.py                    # Dossier courant, avec confirmation
  python rename_audio_by_timestamp.py /chemin/dossier    # Dossier spécifique
  python rename_audio_by_timestamp.py --dry-run          # Aperçu sans renommer
  python rename_audio_by_timestamp.py --no-recursive     # Non récursif
        """
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="Dossier à traiter (défaut: dossier courant)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Afficher les renommages sans les appliquer"
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Ne pas traiter les sous-dossiers"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Affichage détaillé"
    )

    args = parser.parse_args()

    root_dir = Path(args.directory).resolve()
    if not root_dir.exists():
        print(f"Erreur: Le dossier '{root_dir}' n'existe pas", file=sys.stderr)
        return 1
    if not root_dir.is_dir():
        print(f"Erreur: '{root_dir}' n'est pas un dossier", file=sys.stderr)
        return 1

    print(f"Dossier: {root_dir}")
    print(f"Récursif: {not args.no_recursive}")
    print(f"Dry-run: {args.dry_run}")
    print("-" * 60)

    renamed, errors = process_directory(root_dir, args.dry_run, not args.no_recursive)

    print("-" * 60)
    if args.dry_run:
        print(f"Aperçu: {renamed} fichier(s) seraient renommés")
    else:
        print(f"Terminé: {renamed} fichier(s) renommé(s)")
    if errors:
        print(f"Erreurs: {errors} fichier(s)")

    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())