/* R33 — pencacah rank-order ETRCP-LE dalam C. Butir 1 Reviewer 2, diukur sendiri.
 *
 * Untuk tiap ronde M=8: cacah kandidat (RO1,RO2) di seluruh ruang (8!)^2,
 * DIURUTKAN menurut jarak Cayley RO2-dari-RO1 menaik. Tiap kandidat diuji
 * terhadap komitmen publik c (orakel luring gratis). Berhenti pada pemulihan.
 *
 * Kripto byte-identik dengan pipeline hidup:
 *   - Ascon-Hash v1.2 (a=b=12, rate=8), ditulis tangan; cocok paket python `ascon`.
 *   - SHAKE-256 via OpenSSL EVP; terbukti byte-identik dengan hashlib.shake_256.
 *
 * Gerbang kebenaran: PIN yang dipulihkan WAJIB sama dengan ground truth kolom
 * terakhir target; kalau tidak, program abort. Ground truth TIDAK dipakai untuk
 * memandu pencarian, hanya untuk verifikasi setelah ketemu.
 *
 * Luring penuh. Tidak menyentuh Bob, tidak menyentuh files/.
 *
 * Bangun: cc -O3 -march=native -fopenmp enumerate.c -lcrypto -o enumerate
 * Jalan : ./enumerate targets.tsv [maxdist]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <openssl/evp.h>
#ifdef _OPENMP
#include <omp.h>
#endif

#define L 256          /* panjang PIN, bit */
#define M 8            /* elemen rank order */
#define NPERM 40320    /* 8! */

/* ---------- Ascon-Hash v1.2 ---------- */
static inline uint64_t rotr(uint64_t x, int r){ return (x>>r)|(x<<(64-r)); }

static void ascon_perm(uint64_t S[5], int rounds){
    for(int r=12-rounds;r<12;r++){
        S[2]^=(uint64_t)(0xf0 - r*0x10 + r);          /* konstanta ronde */
        S[0]^=S[4]; S[4]^=S[3]; S[2]^=S[1];
        uint64_t T[5];
        for(int i=0;i<5;i++) T[i]=(~S[i])&S[(i+1)%5];
        for(int i=0;i<5;i++) S[i]^=T[(i+1)%5];
        S[1]^=S[0]; S[0]^=S[4]; S[3]^=S[2]; S[2]^=~(uint64_t)0;
        S[0]^=rotr(S[0],19)^rotr(S[0],28);
        S[1]^=rotr(S[1],61)^rotr(S[1],39);
        S[2]^=rotr(S[2], 1)^rotr(S[2], 6);
        S[3]^=rotr(S[3],10)^rotr(S[3],17);
        S[4]^=rotr(S[4], 7)^rotr(S[4],41);
    }
}
/* big-endian load of 8 bytes */
static inline uint64_t be64(const uint8_t*p){
    uint64_t v=0; for(int i=0;i<8;i++) v=(v<<8)|p[i]; return v;
}
/* Ascon-Hash: 32-byte tag ke out[32] */
static void ascon_hash(const uint8_t*msg, size_t len, uint8_t out[32]){
    uint64_t S[5];
    /* IV bytes: [0, rate*8=64, a=12, a-b=0] + tagspec(256 as 4 bytes BE) + zero32 */
    uint8_t iv[40]={0,64,12,0, 0,0,1,0};   /* 256 = 0x00000100 big-endian */
    for(int w=0;w<5;w++) S[w]=be64(iv+8*w);
    ascon_perm(S,12);
    /* absorb, rate 8, pad 0x80 */
    size_t full = len - (len%8);
    size_t i=0;
    for(; i<full; i+=8){ S[0]^=be64(msg+i); ascon_perm(S,12); }
    uint8_t last[8]={0}; size_t rem=len-full;
    for(size_t k=0;k<rem;k++) last[k]=msg[full+k];
    last[rem]=0x80;
    S[0]^=be64(last); ascon_perm(S,12);
    /* squeeze 32 bytes */
    for(int blk=0; blk<4; blk++){
        uint64_t v=S[0];
        for(int b=0;b<8;b++) out[blk*8+b]=(v>>((7-b)*8))&0xff;
        ascon_perm(S,12);
    }
}

/* ---------- SHAKE-256 via OpenSSL, per-thread ctx ---------- */
static void shake256(EVP_MD_CTX*ctx, const uint8_t*in, size_t inlen,
                     uint8_t*out, size_t outlen){
    EVP_DigestInit_ex(ctx, EVP_shake256(), NULL);
    EVP_DigestUpdate(ctx, in, inlen);
    EVP_DigestFinalXOF(ctx, out, outlen);
}

/* ---------- primitif serangan ---------- */
/* seed = Ascon-Hash( "a0,a1,..|b0,b1,.." ) atas dua permutasi 0..7 */
static void ro_seed(const int a[M], const int b[M], uint8_t seed[32]){
    char s[64]; int n=0;
    for(int i=0;i<M;i++){ if(i)s[n++]=','; s[n++]='0'+a[i]; }
    s[n++]='|';
    for(int i=0;i<M;i++){ if(i)s[n++]=','; s[n++]='0'+b[i]; }
    ascon_hash((const uint8_t*)s, n, seed);
}
/* Fisher-Yates identik derive_shuffle_pattern: st=SHAKE256(seed) 16*L byte */
static void shuffle_pattern(EVP_MD_CTX*ctx, const uint8_t seed[32], int pat[L]){
    static _Thread_local uint8_t st[16*L];
    shake256(ctx, seed, 32, st, 16*L);
    for(int i=0;i<L;i++) pat[i]=i;
    for(int i=L-1;i>0;i--){
        /* j = int(st[16i:16i+16], big) % (i+1) */
        unsigned mod=i+1, r=0;
        const uint8_t*p=st+16*i;
        for(int k=0;k<16;k++) r=(unsigned)(((uint64_t)r*256 + p[k])%mod);
        int t=pat[i]; pat[i]=pat[r]; pat[r]=t;
    }
}
/* mask bits ke maskbit[L] (0/1); SHAKE256(seed||"|PINMASK|v1") 32 byte */
static void pin_mask(EVP_MD_CTX*ctx, const uint8_t seed[32], uint8_t maskbit[L]){
    uint8_t in[43]; memcpy(in,seed,32);
    memcpy(in+32,"|PINMASK|v1",11);
    uint8_t st[32];
    shake256(ctx, in, 43, st, 32);
    for(int k=0;k<L;k++) maskbit[k]=(st[k/8]>>(7-(k%8)))&1;
}
/* uji satu kandidat. payloadbit/cbytes ronde; kembali 1 bila cocok, isi pin_out */
static int try_candidate(EVP_MD_CTX*ctx, const int a[M], const int b[M],
                         const uint8_t payloadbit[L], const uint8_t cbytes[32],
                         char pin_out[L]){
    uint8_t seed[32]; ro_seed(a,b,seed);
    int pat[L]; shuffle_pattern(ctx,seed,pat);
    uint8_t mk[L]; pin_mask(ctx,seed,mk);
    /* un = payload XOR mask ; pin[pat[i]] = un[i] */
    char pin[L];
    for(int i=0;i<L;i++){
        int un = payloadbit[i]^mk[i];
        pin[pat[i]] = '0'+un;
    }
    uint8_t tag[32];
    ascon_hash((const uint8_t*)pin, L, tag);
    if(memcmp(tag,cbytes,32)!=0) return 0;
    memcpy(pin_out,pin,L); return 1;
}

/* ---------- enumerasi permutasi + jarak Cayley ---------- */
static int PERMS[NPERM][M];         /* semua 8! permutasi, urutan leksikografik */
static int GROUP_OFF[9];            /* offset kelompok bobot Cayley 0..7 di GDISP */
static int GDISP[NPERM][M];         /* permutasi displacement, dikelompok per bobot */
static int GCNT[8];                 /* cacah per bobot */

static int cayley_weight(const int e[M]){   /* 8 - jumlah siklus */
    int seen[M]={0}, cyc=0;
    for(int i=0;i<M;i++) if(!seen[i]){ cyc++; int j=i; while(!seen[j]){seen[j]=1;j=e[j];} }
    return M-cyc;
}
static int next_perm(int*a,int n){  /* std::next_permutation, kembali 1 bila ada */
    int i=n-2; while(i>=0 && a[i]>=a[i+1]) i--;
    if(i<0) return 0;
    int j=n-1; while(a[j]<=a[i]) j--;
    int t=a[i];a[i]=a[j];a[j]=t;
    for(int l=i+1,r=n-1;l<r;l++,r--){t=a[l];a[l]=a[r];a[r]=t;}
    return 1;
}
static void gen_all_perms(void){
    int idx[M]; for(int i=0;i<M;i++) idx[i]=i;
    int n=0;
    do{ memcpy(PERMS[n++],idx,sizeof idx); } while(next_perm(idx,M));
    /* kelompokkan menurut bobot Cayley dari identitas */
    for(int w=0;w<8;w++) GCNT[w]=0;
    static int tmp_w[NPERM];
    for(int i=0;i<NPERM;i++){ tmp_w[i]=cayley_weight(PERMS[i]); GCNT[tmp_w[i]]++; }
    GROUP_OFF[0]=0; for(int w=0;w<8;w++) GROUP_OFF[w+1]=GROUP_OFF[w]+GCNT[w];
    int cur[8]; for(int w=0;w<8;w++) cur[w]=GROUP_OFF[w];
    for(int i=0;i<NPERM;i++){ int w=tmp_w[i]; memcpy(GDISP[cur[w]++],PERMS[i],sizeof PERMS[i]); }
}
/* b = a ∘ e  (fungsi: b[i]=a[e[i]]) → cayley(a,b)=bobot(e) */
static inline void compose(const int a[M], const int e[M], int b[M]){
    for(int i=0;i<M;i++) b[i]=a[e[i]];
}

/* ---------- satu ronde ---------- */
typedef struct {
    char sess[32]; char block[16]; int true_d;
    uint8_t payloadbit[L]; uint8_t cbytes[32];
    int true_a[M], true_b[M]; char true_pin[L];
    /* hasil */
    int found, hit_d, capped; long long tried; double secs; char rec_pin[L];
} Round;

static void hex2bytes(const char*h, uint8_t*o, int nb){
    for(int i=0;i<nb;i++){ unsigned v; sscanf(h+2*i,"%2x",&v); o[i]=v; }
}

static void attack_round(Round*R, int maxdist, long long budget){
    EVP_MD_CTX*ctx=EVP_MD_CTX_new();
    struct timespec t0,t1; clock_gettime(CLOCK_MONOTONIC,&t0);
    long long tried=0; int found=0, capped=0;
    char pin_out[L];
    for(int r=0; r<=maxdist && !found && !capped; r++){
        int gstart=GROUP_OFF[r], gend=GROUP_OFF[r+1];
        for(int ai=0; ai<NPERM && !found && !capped; ai++){
            const int*a=PERMS[ai];
            for(int gi=gstart; gi<gend; gi++){
                int b[M]; compose(a,GDISP[gi],b);
                tried++;
                if(try_candidate(ctx,a,b,R->payloadbit,R->cbytes,pin_out)){
                    found=1; R->hit_d=r;
                    memcpy(R->rec_pin,pin_out,L);
                    break;
                }
                if(budget && tried>=budget){ capped=1; break; }   /* anggaran habis: ekor mahal */
            }
        }
    }
    R->capped=capped;
    clock_gettime(CLOCK_MONOTONIC,&t1);
    R->secs=(t1.tv_sec-t0.tv_sec)+(t1.tv_nsec-t0.tv_nsec)*1e-9;
    R->tried=tried; R->found=found;
    EVP_MD_CTX_free(ctx);
}

int main(int argc, char**argv){
    if(argc<2){ fprintf(stderr,"pakai: %s targets.tsv [maxdist=7] [budget=0(tanpa batas)]\n",argv[0]); return 1; }
    int maxdist = argc>2 ? atoi(argv[2]) : 7;
    if(maxdist>7) maxdist=7;
    long long budget = argc>3 ? atoll(argv[3]) : 0;   /* 0 = tanpa batas */

    gen_all_perms();
    fprintf(stderr,"[init] 8! perm; cacah per bobot Cayley:");
    for(int w=0;w<8;w++) fprintf(stderr," %d:%d",w,GCNT[w]);
    fprintf(stderr,"\n");

    FILE*f=fopen(argv[1],"r");
    if(!f){ perror("targets"); return 1; }
    int nr; if(fscanf(f,"%d\n",&nr)!=1){ fprintf(stderr,"format\n"); return 1; }
    Round*rounds=calloc(nr,sizeof(Round));
    char*line=NULL; size_t cap=0;
    for(int i=0;i<nr;i++){
        if(getline(&line,&cap,f)<0){ fprintf(stderr,"baris %d hilang\n",i); return 1; }
        char payload[512], chex[128], aS[64], bS[64], pin[512];
        Round*R=&rounds[i];
        sscanf(line,"%31[^\t]\t%15[^\t]\t%d\t%511[^\t]\t%127[^\t]\t%63[^\t]\t%63[^\t]\t%511[^\t\n]",
               R->sess,R->block,&R->true_d,payload,chex,aS,bS,pin);
        for(int k=0;k<L;k++) R->payloadbit[k]=payload[k]-'0';
        hex2bytes(chex,R->cbytes,32);
        { int n=0,v; char*p=aS; while(sscanf(p,"%d",&v)==1){R->true_a[n++]=v; p=strchr(p,','); if(!p)break; p++;} }
        { int n=0,v; char*p=bS; while(sscanf(p,"%d",&v)==1){R->true_b[n++]=v; p=strchr(p,','); if(!p)break; p++;} }
        memcpy(R->true_pin,pin,L);
    }
    fclose(f);

    fprintf(stderr,"[run] %d ronde, maxdist=%d, budget=%lld/ronde\n",nr,maxdist,budget);
    int done=0;
    #pragma omp parallel for schedule(dynamic,1)
    for(int i=0;i<nr;i++){
        attack_round(&rounds[i],maxdist,budget);
        Round*R=&rounds[i];
        #pragma omp critical
        {
            done++;
            fprintf(stderr,"[%2d/%d] %-11s blok %-4s d=%d %-8s tried=%-13lld %.1fs\n",
                    done,nr,R->sess,R->block,R->true_d,
                    R->found?"PULIH":(R->capped?"anggaran":"gagal"), R->tried, R->secs);
            fflush(stderr);
        }
    }

    /* verifikasi + laporan */
    int fell=0, badgate=0; double tot=0; long long tottry=0;
    printf("sess\tblock\ttrue_d\thit_d\ttried\tsecs\tfound\tgate\n");
    for(int i=0;i<nr;i++){
        Round*R=&rounds[i];
        int gate = R->found && memcmp(R->rec_pin,R->true_pin,L)==0;
        if(R->found && R->hit_d!=R->true_d) gate=0; /* harus jatuh persis di jarak sebenarnya */
        if(R->found) fell++;
        if(R->found && !gate) badgate++;
        tot+=R->secs; tottry+=R->tried;
        printf("%s\t%s\t%d\t%d\t%lld\t%.2f\t%d\t%s\n",
               R->sess,R->block,R->true_d, R->found?R->hit_d:-1,
               R->tried,R->secs,R->found, gate?"OK":(R->found?"SALAH":"-"));
    }
    fprintf(stderr,"\n[hasil] %d/%d ronde jatuh (maxdist=%d); %lld total kandidat; "
            "%.1f s waktu-CPU gabungan\n", fell,nr,maxdist,tottry,tot);
    if(badgate){ fprintf(stderr,"[GERBANG GAGAL] %d ronde: PIN pulih != ground truth. HASIL BATAL.\n",badgate); return 2; }
    fprintf(stderr,"[gerbang] semua pemulihan cocok ground truth.\n");
    return 0;
}
