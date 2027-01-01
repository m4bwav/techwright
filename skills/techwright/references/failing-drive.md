# A failing drive: get the data off

For a drive with STOP findings, read errors, freezes when a folder opens, or sizes and names that turn to nonsense. Every time it starts may be the last, so agree on the plan before it is switched on again.

## First
- **Stop using it.** No `chkdsk`, no "repair this drive", no defragmenting, no long self test, no reinstall on it. Repairing a file system on a drive with read errors usually loses more. If it is the system drive, shut the PC down.
- **Ask what is on it that exists nowhere else.** Nothing: replace the drive and restore the backup.
- **Take it to a data recovery lab, and do not try first,** when it clicks or grinds, is not seen in the firmware or on another port, was dropped or got wet, or holds something that cannot be replaced and is worth a few hundred dollars or more. Opening a drive is clean room work. A lab, not a PC shop that runs software on it; ask for a price first, and for "no data, no fee".
- Try another cable, port and enclosure once. Many "dead" external drives have a dead enclosure.

## Which copy
- **It still reads without errors or pauses** (only a warning in `disk`): copy the files that matter most with an ordinary copy, then the rest.
- **A read fails or hangs:** stop copying folders. Each retry wears the worst places first. Make an image, good areas first, with GNU ddrescue, and do all further work on the image.

## The image
Needed: a healthy drive with more free space than the whole size of the failing one (not its used space; NTFS, exFAT or ext4, since FAT32 stops at 4 GB a file), and a Linux stick made on another PC. SystemRescue (https://www.system-rescue.org/) has ddrescue on it. The manual advises against running it under Windows.

1. Boot the stick. `lsblk -o NAME,SIZE,MODEL,SERIAL,MOUNTPOINTS`: find the failing drive by its serial number and have the owner confirm it. Do not mount it. Mount the healthy one, here at `/mnt/good`. Names like `sdX` can change after a restart, so look again each time.
2. Everything that reads easily: `ddrescue -n /dev/sdX /mnt/good/rescue.img /mnt/good/rescue.map`. First the failing drive, then the image, then the map. Swapped names can destroy the data, so check the line against the serial number before Enter.
3. Then the hard places, three tries each: `ddrescue -d -r3 /dev/sdX /mnt/good/rescue.img /mnt/good/rescue.map`. Where `lsblk -o NAME,LOG-SEC` says 4096, add `-b4096` to both lines.

The map file is the memory of the work: with the same three names Ctrl+C, a crash or a restart costs nothing, and a second run fills only the gaps. Keep it next to the image. If the drive drops out or gets hot, let it rest and run the same line again. If step 2 crawls and the drive gets worse, stop and think of the lab again.

## Files from the image
Keep `rescue.img` as it is. Work on a copy when there is room for one.

- **Which files are spoiled?** Sectors that never read are zeros in the image: the file has its full size, opens or copies without an error, and is broken. In the rehearsal below that was true of 17 to 33 files in 300. Mark those places in a copy, then look for the mark:

  ```
  cd /mnt/good; mkdir -p /mnt/x
  cp rescue.img work.img; cp rescue.map work.map; printf 'BAD-SECTOR ' > mark
  ddrescue --fill-mode=- mark work.img work.map
  losetup -rP --find --show work.img        # prints /dev/loopN; partitions are loopNp1, loopNp2 ...
  mount -o ro /dev/loopNp2 /mnt/x           # a Linux (ext4) partition refuses? -o ro,noload
  grep -rlaF 'BAD-SECTOR ' /mnt/x > spoiled-files.txt 2> unreadable-files.txt
  ```

  `unreadable-files.txt` names the files whose entry itself is gone ("Input/output error"): they will be missing from the copy. Then mount `rescue.img` the same way and copy everything out. Files on either list come from an older backup, or are kept with a warning.
- **It does not mount:** a drive that froze or was pulled out leaves an open journal, and ext4 then refuses a read-only mount of a sound image; `mount -o ro,noload` opens it. Only if that fails too, the damage hit the file system itself. Repair a copy (`e2fsck` for Linux; for NTFS attach the copy on Windows and run `chkdsk` on it), never the drive. Still nothing: PhotoRec pulls files out without names.
- Open ten files of different kinds before anyone calls it done. Then retire the drive, and set up the backup that was missing ([backup.md](backup.md)).

## What was checked
Options read in the manual of ddrescue 1.30 (https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html, 2027-01-01). Rehearsed the same day with its test mode on eight made-up ext4 images with about 40 bad places each and on one disk image with two partitions, and with real read errors under the program (Linux device mapper) on two more ext4 and three NTFS images, never on a real failing drive. Interrupted runs went on where they stopped; the mark named every spoiled file and no other; on one NTFS image 4 of 300 files had lost their entry and only `unreadable-files.txt` had them; one image did not mount, and a repaired copy did. `chkdsk` on an image, PhotoRec and a real drive were not tried: say so. To rehearse: `ddrescue -H errors.map good.img out.img out.map`, where the `-` blocks of `errors.map` count as read errors.
