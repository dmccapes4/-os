/* SPDX-License-Identifier: BSD-2-Clause
 * Narrow equivalent of Qualcomm boot_control's ATTR_BOOT_SUCCESSFUL update.
 * This handset's ABL reads the boot_<slot> GPT entry in FindBootableSlot().
 * No generic GPT editing, slot switching, misc writing, or partition-data I/O.
 * Identity sector preimages are generated from the reviewed Krotoa evidence.
 * Adapted from the read-only Kangaroo Park boot-control source reference.
 */
#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>
#include "reviewed_identity.h"

#define S 4096
#define N 4
static const uint64_t sectors[N] = {1, 2, 241659, 241663};
static const char *names[N] = {"primary_header.bin", "primary_table.bin",
                             "backup_table.bin", "backup_header.bin"};
static const char disk_guid[] = "82813d66-609a-40aa-8ada-1c340feb73a2";
static const char part_guid[] = "4e175751-08ef-3b45-e032-b418170390e3";
static const uint64_t bytes = UINT64_C(989855744);
static const uint64_t old_attr = REVIEWED_OLD_ATTRIBUTES;
static const uint64_t success_bit = UINT64_C(1) << 54;
static void fail(const char *s) { fprintf(stderr, "STOP: %s\n", s); exit(2); }
static uint32_t r32(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static uint64_t r64(const unsigned char *p) { return r32(p) | (uint64_t)r32(p+4)<<32; }
static void w32(unsigned char *p, uint32_t v) {
    for (int i=0; i<4; i++) p[i]=(unsigned char)(v>>(i*8));
}
static void w64(unsigned char *p, uint64_t v) {
    for (int i=0; i<8; i++) p[i]=(unsigned char)(v>>(i*8));
}
static uint32_t crc32(const unsigned char *p, size_t n) {
    uint32_t c=~UINT32_C(0);
    while (n--) { c^=*p++; for (int i=0;i<8;i++) c=(c>>1)^((c&1)?UINT32_C(0xedb88320):0); }
    return ~c;
}
static void read_at(int fd, void *buf, size_t n, uint64_t off) {
    size_t done=0;
    while (done<n) {
        ssize_t k=pread(fd,(char *)buf+done,n-done,(off_t)(off+done));
        if (k<0 && errno==EINTR) continue;
        if (k<=0) fail("short or failed metadata read");
        done+=(size_t)k;
    }
}
static void write_at(int fd, const void *buf, size_t n, uint64_t off) {
    size_t done=0;
    while (done<n) {
        ssize_t k=pwrite(fd,(const char *)buf+done,n-done,(off_t)(off+done));
        if (k<0 && errno==EINTR) continue;
        if (k<=0) fail("metadata write failed; retain backups and inspect both GPT copies");
        done+=(size_t)k;
    }
    if (fsync(fd)) fail("metadata fsync failed; inspect both GPT copies");
}
static void read_metadata(int fd, unsigned char d[N][S]) {
    for (int i=0;i<N;i++) read_at(fd,d[i],S,sectors[i]*S);
}
static void check_header(const unsigned char h[S], uint64_t mine, uint64_t other) {
    unsigned char copy[S]; memcpy(copy,h,S);
    uint32_t hs=r32(h+12), saved=r32(h+16);
    if (memcmp(h,"EFI PART",8) || r32(h+8)!=0x10000 || hs!=92 ||
        r64(h+24)!=mine || r64(h+32)!=other || r32(h+80)!=25 || r32(h+84)!=128)
        fail("unexpected GPT header layout");
    w32(copy+16,0);
    if (crc32(copy,hs)!=saved) fail("GPT header CRC mismatch");
}
static void validate(unsigned char d[N][S]) {
    check_header(d[0],1,241663); check_header(d[3],241663,1);
    if (r64(d[0]+72)!=2 || r64(d[3]+72)!=241659 ||
        memcmp(d[0]+40,d[3]+40,32) || memcmp(d[1],d[2],25*128))
        fail("primary and backup GPT geometry/table disagree");
    if (crc32(d[1],25*128)!=r32(d[0]+88) || crc32(d[2],25*128)!=r32(d[3]+88))
        fail("GPT partition-array CRC mismatch");
    const unsigned char *e=d[1]+15*128;
    static const unsigned char expected_name[14]={'b',0,'o',0,'o',0,'t',0,'_',0,'b',0,0,0};
    if (memcmp(e+56,expected_name,sizeof(expected_name)) || r64(e+32)!=65332 || r64(e+40)!=89907)
        fail("entry16 is not the reviewed boot_b extent");
}
static void make_postimage(unsigned char post[N][S]) {
    memcpy(post,reviewed_preimage,sizeof(reviewed_preimage));
    for (int t=1;t<=2;t++) w64(post[t]+15*128+48,old_attr|success_bit);
    for (int h=0;h<=3;h+=3) {
        w32(post[h]+88,crc32(post[h==0?1:2],25*128));
        w32(post[h]+16,0); w32(post[h]+16,crc32(post[h],r32(post[h]+12)));
    }
    validate(post);
}
static void check_size(int fd, int fixture) {
    struct stat st; if (fstat(fd,&st)) fail("cannot stat target");
    uint64_t actual=0; int sector=0;
    if (fixture) {
        if (!S_ISREG(st.st_mode)) fail("--fixture accepts only regular files");
        actual=(uint64_t)st.st_size; sector=S;
    } else {
        if (!S_ISBLK(st.st_mode)) fail("--device requires a block device");
        if (ioctl(fd,BLKGETSIZE64,&actual) || ioctl(fd,BLKSSZGET,&sector)) fail("cannot inspect block geometry");
    }
    if (actual!=bytes || sector!=S) fail("target size or logical sector differs from reviewed handset LUN");
}
static void backup_before(const char *dir, unsigned char d[N][S]) {
    if (mkdir(dir,0700)) fail("backup directory must be new and creatable");
    char path[4096];
    for (int i=0;i<N;i++) {
        int n=snprintf(path,sizeof(path),"%s/%s",dir,names[i]);
        if (n<0 || (size_t)n>=sizeof(path)) fail("backup pathname too long");
        int fd=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);
        if (fd<0) fail("cannot create before-image");
        write_at(fd,d[i],S,0);
        if (close(fd)) fail("before-image close failed");
    }
    int fd=open(dir,O_RDONLY|O_DIRECTORY);
    if (fd<0 || fsync(fd)) fail("cannot sync before-image directory");
    close(fd);
}
static void usage(void) {
    fprintf(stderr,"Usage: mark-boot-successful --device /dev/sdf [--mark-successful --confirm-disk-guid GUID --confirm-partuuid GUID --backup-dir NEWDIR]\n"
                   "Host tests only: substitute --fixture REGULAR_FILE. Default is read-only audit.\n");
    exit(2);
}
int main(int argc,char **argv) {
    const char *path=NULL,*confirm_disk=NULL,*confirm_part=NULL,*backup=NULL;
    int fixture=0,mark=0;
    for (int i=1;i<argc;i++) {
        if (!strcmp(argv[i],"--mark-successful")) mark=1;
        else if ((!strcmp(argv[i],"--device") || !strcmp(argv[i],"--fixture")) && i+1<argc) {
            if (path) usage();
            fixture=!strcmp(argv[i],"--fixture"); path=argv[++i];
        } else if (!strcmp(argv[i],"--confirm-disk-guid") && i+1<argc) confirm_disk=argv[++i];
        else if (!strcmp(argv[i],"--confirm-partuuid") && i+1<argc) confirm_part=argv[++i];
        else if (!strcmp(argv[i],"--backup-dir") && i+1<argc) backup=argv[++i];
        else usage();
    }
    if (!path) usage();
    if (mark && (!confirm_disk || strcmp(confirm_disk,disk_guid) || !confirm_part || strcmp(confirm_part,part_guid) || !backup))
        fail("explicit mark flag requires exact disk/partition identity confirmations and a new backup directory");
    int fd=open(path,O_RDONLY|O_CLOEXEC); if (fd<0) fail("cannot open target for read-only audit");
    check_size(fd,fixture);
    unsigned char before[N][S],post[N][S],again[N][S];
    read_metadata(fd,before); validate(before); make_postimage(post);
    int already=!memcmp(before,post,sizeof(post));
    if (!already && memcmp(before,reviewed_preimage,sizeof(before)))
        fail("target metadata differs from immutable reviewed preimages; no write permitted");
    printf("{\"disk_guid\":\"%s\",\"partition\":\"boot_b\",\"partuuid\":\"%s\",\"entry_index_one_based\":16,\"first_lba\":65332,\"last_lba\":89907,\"logical_sector_bytes\":4096,\"disk_bytes\":989855744,\"old_attributes\":\"0x%016" PRIx64 "\",\"new_attributes\":\"0x%016" PRIx64 "\",\"changed_attribute_bit\":54,\"write_sectors_in_order\":[241659,241663,2,1],\"already_successful\":%s,\"write_requested\":%s}\n",
           disk_guid,part_guid,old_attr,old_attr|success_bit,already?"true":"false",mark?"true":"false");
    fflush(stdout); close(fd);
    if (!mark || already) return 0;
    fd=open(path,O_RDWR|O_SYNC|O_CLOEXEC); if (fd<0) fail("cannot open target for explicit metadata update");
    if (flock(fd,LOCK_EX|LOCK_NB)) fail("another process holds the device lock");
    check_size(fd,fixture); read_metadata(fd,again);
    if (memcmp(again,before,sizeof(before))) fail("metadata changed after audit; refusing write");
    backup_before(backup,before);
    const int order[N]={2,3,1,0};
    for (int j=0;j<N;j++) {
        int i=order[j]; write_at(fd,post[i],S,sectors[i]*S);
        read_at(fd,again[i],S,sectors[i]*S);
        if (memcmp(again[i],post[i],S)) fail("metadata readback mismatch; retain before-images");
    }
    read_metadata(fd,again); validate(again);
    if (memcmp(again,post,sizeof(post))) fail("final whole-metadata readback mismatch");
    if (close(fd)) fail("target close failed");
    puts("{\"status\":\"SUCCESSFUL_BIT_SET_AND_BOTH_GPT_COPIES_VERIFIED\",\"partition_data_written\":false,\"misc_written\":false}");
    return 0;
}
