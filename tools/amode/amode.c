/* K-3 1.43 "A mode" for manual lenses (feature amode; body-tested as test 33). Own code; mechanisms and hook sites follow
 * the K-3 II mod (Kai: mod_mlens.c, mod_mlav.c, mod_lens.c, stage 2.76), mapped to K-3 1.43 and verified side by side.
 *
 * Lens list (table written by k3mod/amode.py / builder.js, format "name, max aperture, A|S|M" per line):
 *   S = auto aperture without contacts (K, M, ...): rear-dial aperture, display/EXIF, Av exposure correction
 *   M = manual stop-down (M42 ...): rear-dial aperture, display/EXIF only
 *   A = lens with contacts: only the lens name in EXIF LensModel. Allowed for lenses without lens data (Pentax-A) and
 *       for lenses whose ID is on the third-party list (0x02B1B000; ExifTool's generic "Sigma or Tamron" IDs).
 *   S/M zooms are expanded by the builder into several entries (one per focal step).
 * Selection: hold AE-L + turn the front dial, in every mode; the name shows in Live View for 3 s (and for 3 s when
 *   Live View starts). Without contacts (modes 0xA/0xB/0xC/0x11) the list holds the S/M entries, otherwise the A
 *   entries. Picking an entry for a lens without lens data sets the SR focal length; such a profile only counts while
 *   its focal length matches the SR focal length (setting 0x94). For a third-party lens the profile counts while the
 *   mounted lens's ID equals the stored one.
 * Saved settings (global, never reset by the menu reset, unused by the firmware): 0x27E = profile (1..n, 0 none),
 *   0x27F = aperture Av8 code (0 = the profile's max aperture) or, for a third-party A lens, its lens ID.
 *   RAM: AE grid slots 1430..1438 (LV-call time, name timer, exposure latches). Slot 1439 belongs to ettr.
 * No .data/.bss, no division. */
#include <stdint.h>
typedef uint32_t u32; typedef int32_t s32; typedef uint16_t u16; typedef uint8_t u8;
#define RD32(a) (*(volatile const u32 *)(uintptr_t)(a))
#define RD16(a) (*(volatile const u16 *)(uintptr_t)(a))
#define RD8(a)  (*(volatile const u8 *)(uintptr_t)(a))
#define WR32(a, v) (*(volatile u32 *)(uintptr_t)(a) = (u32)(v))

/* firmware (amode.ld) */
extern void *fw_cam(void);
extern u32 fw_set_cur(void *cam, u32 id);
extern void fw_set_put(u32 store, u32 id, u32 v, u32 slot);
extern u32 fw_lens_type(void *cam);
extern u32 fw_mode(void *cam);
extern u32 fw_step2(u32 z, u32 av, s32 n);
extern u32 fw_step3(u32 z, u32 av, s32 n);
extern u32 fw_sw(u32 blk, u32 id);
extern const u16 fw_ftab[];
extern const u16 fw_focal_mm[];
extern void fw_foc_set(u32 store, u32 idx);
extern int fw_exif_orig(u32 prov, u32 tag);
extern void fw_mn_fnum(u32 prov, u32 tag);
extern int fw_mn_focal(u32 prov, u32 tag);
extern u32 fw_exif_mode(u32 prov);
extern u32 am_mn_mode(u32 prov);
extern void fw_tag_word(u32 tag, u32 i, u32 v);
extern void fw_tag_half(u32 tag, u32 i, u32 v);
extern void fw_tag_copy(u32 tag, const void *src, u32 n);
extern void fw_push_back(u32 list, u32 tag);
extern u32 fw_tag_alloc(u32 size);
extern void fw_tag_ascii(u32 obj, u32 id, u32 typ, u32 n, u32 init);
extern void fw_tag_delete(u32 obj);
extern u32 fw_snap_get(u32 snap, u32 id);
extern int fw_get_otm(u32 *systim);
extern u32 fw_item(u32 blk, u32 item);
extern u32 fw_cfgobj(void);
extern u32 fw_capab(u32 cfg, u32 id);
extern u32 fw_lvfree(u32 ae);
extern void fw_ld_ctor(void *blk);                      /* 0x026D9E98 lens-data block (0x88 B) */
extern void fw_ld_fill(void *cam, void *blk);           /* 0x026E3404 */
extern u32 fw_ld_item(void *blk, u32 n);                /* 0x026DA13C */
extern void fw_ld_dtor(void *blk);                      /* 0x026DA128 */

#define GUARD   0x4040B924u
#define MGR     0x40477F78u
#define MGR_VT  0x02A52490u
#define AE_VT   0x02A47034u
#define GSLOT(i) (0x4Cu + 4u * (i))
#define TSLOT   GSLOT(1437u)
#define S_PEND  GSLOT(1436u)
#define S_COMMIT GSLOT(1435u)
#define S_HOLD  GSLOT(1434u)
#define S_S     GSLOT(1433u)
#define S_U     GSLOT(1432u)
#define S_TV    GSLOT(1431u)
#define LVSLOT  GSLOT(1430u)                    /* ms of the last LV text call | 1 */
/* lens type = item 1 = MakerNote LensType series (0x025BCE00): <= 2 no lens data (K/M, A); >= 3 lens with data (FA/DA, Sigma, Tamron) */
#define PROF_ID 0x27Eu
#define AV_ID   0x27Fu
#define FOCAL_ID 0x94u
#define FOC_N   38u
#define STEP_ID 0x141u
#define SW_AEL  0x13u
#define AV_MIN  0x44u
#define AV_MAX  0x94u
#define AV_START 0x5Cu
#define LENS_MAX 2u
#define NAME_MS 3000u
#define CAM_STATE 0x40475860u
#define APP_GRD 0x40419E30u
#define APP     0x404801B8u
#define CAP_REQ 0x378u
#define REQ_STOP 0xC0u
#define HOLD_MS 500u
#define RET_NORM 0x024E5CC0u
#define SI_VT   0x02A4C6E0u
#define TAG_FNUM 0x829Du
#define TAG_FL  0x920Au
#define TAG_FL35 0xA405u
#define TAG_MODEL 0xA434u
#define MODEL_N 0x21u
#define K_S 0u
#define K_M 1u
#define K_A 2u

typedef struct { char name[32]; u16 mm; u16 mm_hi; u8 f10; u8 kind; u8 pad[2]; } prof_t;   /* 40 bytes */
extern const prof_t am_prof[];
extern const u32 am_nprof;
extern const u8 am_3rd[];                               /* 16 x 32-byte bitsets: lens type (series) x ID; 1 = third-party lens (ExifTool) */

static int ptr_ok(u32 p) { return (p & 3u) == 0 && p >= 0x40000000u && p < 0x7FF00000u; }

/* ---- RAM (AE grid slots) ---- */
__attribute__((noinline)) static u32 base(void)
{
    u32 ae;
    if (!(RD32(GUARD) & 1u) || RD32(MGR) != MGR_VT) return 0;
    ae = RD32(MGR + 0xCu);
    if (!ptr_ok(ae) || RD32(ae) != AE_VT) return 0;
    return ae;
}
static u32 now_ms(void)
{
    u32 t[2] = {0, 0};
    return fw_get_otm(t) == 0 ? t[1] : 0u;
}

/* ---- saved settings ---- */
static u32 store_of(void *cam) { u32 s = RD32((u32)(uintptr_t)cam + 0xCu); return ptr_ok(s) ? s : 0u; }
static u32 get_prof(void *cam) { u32 k = fw_set_cur(cam, PROF_ID) & 0xFFu; return k <= am_nprof ? k : 0u; }
static u32 get_av(void *cam) { return fw_set_cur(cam, AV_ID) & 0xFFu; }
static void put(void *cam, u32 id, u32 v)
{
    u32 s = store_of(cam);
    if (s && (fw_set_cur(cam, id) & 0xFFu) != v) fw_set_put(s, id, v, 0u);
}

/* ---- apertures ---- */
static const u16 av_thr[80] = {
    103, 107, 112, 117, 122, 127, 133, 139, 145, 151, 158, 165, 172, 180, 188, 196, 205, 214, 223, 233,
    244, 254, 266, 277, 290, 302, 316, 330, 344, 359, 375, 392, 409, 427, 446, 466, 487, 508, 531, 554,
    579, 604, 631, 659, 688, 718, 750, 783, 818, 854, 892, 931, 973, 1016, 1061, 1108, 1157, 1208, 1261, 1317,
    1375, 1436, 1500, 1566, 1636, 1708, 1784, 1862, 1945, 2031, 2121, 2215, 2313, 2415, 2522, 2634, 2750, 2872, 2999, 3132,
};
__attribute__((noinline)) u32 av_f10(u32 av)
{
    u32 m = av & 7u;
    if (av < AV_MIN || av > AV_MAX) return 0;
    if (m == 0u || m == 4u) return fw_ftab[av - 0x43u];
    if (m == 1u || m == 7u) return fw_ftab[0x6Cu + av - 0x43u];
    return 0;
}
__attribute__((noinline)) u32 f10_av(u32 f10)
{
    u32 x = f10 * 10u, k = 0;
    while (k < 80u && x >= av_thr[k]) k++;
    return AV_MIN + k;
}
__attribute__((noinline)) u32 eff_f10(u32 s, u32 pf, u32 *av)
{
    u32 open = pf ? f10_av(pf) : 0u, f = av_f10(s);
    if (f && s > open) { *av = s; return f; }
    *av = open;
    return open ? pf : 0u;
}
__attribute__((noinline)) u32 dial_new(u32 s, u32 pf, s32 n, u32 third)
{
    u32 av, lo = pf ? f10_av(pf) : AV_MIN, v;
    if (!eff_f10(s, pf, &av)) v = AV_START;
    else v = (third ? fw_step3(0, av, n) : fw_step2(0, av, n)) & 0xFFFFu;
    if (v < lo) v = lo;
    if (v > AV_MAX) v = AV_MAX;
    return (pf && v <= lo) ? 0u : v;
}

/* ---- profiles ---- */
__attribute__((noinline)) u32 nearest(u32 mm)
{
    u32 i, best = 0, bd = 0xFFFFFFFFu;
    for (i = 0; i < FOC_N; i++) {
        u32 d = fw_focal_mm[i] > mm ? fw_focal_mm[i] - mm : mm - fw_focal_mm[i];
        if (d < bd) { bd = d; best = i; }
    }
    return best;
}
/* live lens ID low byte (item 0xD) */
__attribute__((noinline)) u32 lens_id(void *cam)
{
    u32 blk[0x88 / 4], v;
    fw_ld_ctor(blk);
    fw_ld_fill(cam, blk);
    v = fw_ld_item(blk, 0xDu) & 0xFFu;
    fw_ld_dtor(blk);
    return v;
}
static int mode_noa(u32 m) { m &= 0xFFu; return m == 0xAu || m == 0xBu || m == 0xCu || m == 0x11u; }
static int kind_fits(u32 kind, int noa) { return noa ? kind != K_A : kind == K_A; }
/* profile k valid for context noa with SR index idx -> k, else 0 (lenses without lens data) */
__attribute__((noinline)) u32 prof_ok(u32 k, int noa, u32 idx)
{
    if (k < 1u || k > am_nprof || !kind_fits(am_prof[k - 1u].kind, noa)) return 0;
    return nearest(am_prof[k - 1u].mm) == idx ? k : 0u;
}
u32 third(u32 lt, u32 id);
/* A profile k for a Sigma/Tamron lens (series 3): stored lens ID (0x27F) must equal the lens's ID */
__attribute__((noinline)) u32 prof_ok_sig(u32 k, u32 sid, u32 id, u32 lt)
{
    if (k < 1u || k > am_nprof || am_prof[k - 1u].kind != K_A || !third(lt, id)) return 0;
    return sid == id ? k : 0u;
}
static int has_data(u32 lt) { return lt > LENS_MAX; }
/* a lens with data whose ID the camera only knows generically (Sigma, Tamron, Tokina ...): may get an A name */
__attribute__((noinline)) u32 third(u32 lt, u32 id) { return lt < 16u && id < 256u && ((am_3rd[lt * 32u + (id >> 3)] >> (id & 7u)) & 1u); }
/* active S/M profile for the live state (lens without contacts / ring off A), else 0 */
static u32 live_prof(void *cam) { return prof_ok(get_prof(cam), 1, fw_set_cur(cam, FOCAL_ID) & 0xFFu); }
static u32 pf_of(u32 k) { return k ? am_prof[k - 1u].f10 : 0u; }
static int active(void *cam) { return cam && fw_lens_type(cam) <= LENS_MAX && mode_noa(fw_mode(cam)); }
static u32 live_f10(void *cam)
{
    u32 av;
    return eff_f10(get_av(cam), pf_of(live_prof(cam)), &av);
}

/* ---- name in LV for NAME_MS after a step ---- */
static void name_mark(void) { u32 b = base(); if (b) WR32(b + TSLOT, now_ms() | 1u); }
static int name_fresh(void)
{
    u32 b = base(), t;
    if (!b) return 0;
    t = RD32(b + TSLOT);
    return t != 0u && now_ms() - (t & ~1u) < NAME_MS;
}

/* rear dial in Av/M without A */
__attribute__((noinline)) void am_rear(s32 n)
{
    void *cam = fw_cam();
    if (!cam || n == 0 || fw_lens_type(cam) > LENS_MAX) return;
    put(cam, AV_ID, dial_new(get_av(cam), pf_of(live_prof(cam)), n, fw_set_cur(cam, STEP_ID) != 0u));
}
/* front dial (all modes): AE-L held -> next/previous profile of the fitting kind (0 = none). 1 = consumed */
__attribute__((noinline)) u32 am_front(u32 obj, s32 n)
{
    void *cam;
    u32 k, cur, i, s;
    int noa;
    if (n == 0 || am_nprof == 0 || !fw_sw(obj + 0x58u, SW_AEL)) return 0;
    cam = fw_cam();
    if (!cam) return 0;
    if (has_data(fw_lens_type(cam)) && !third(fw_lens_type(cam), lens_id(cam))) return 0;   /* Pentax lens: stock dial */
    noa = has_data(fw_lens_type(cam)) ? 0 : mode_noa(fw_mode(cam));
    for (i = 0; i < am_nprof; i++) if (kind_fits(am_prof[i].kind, noa)) break;
    if (i == am_nprof) return 0;                      /* nothing to pick: leave the dial to the camera */
    cur = get_prof(cam);
    if (cur && !kind_fits(am_prof[cur - 1u].kind, noa)) cur = 0;
    k = cur;
    for (i = 0; i <= am_nprof; i++) {                 /* next fitting entry in the direction, wrapping through 0 */
        if (n > 0) k = k >= am_nprof ? 0 : k + 1;
        else k = k == 0 ? am_nprof : k - 1;
        if (k == 0 || kind_fits(am_prof[k - 1u].kind, noa)) break;
    }
    put(cam, PROF_ID, k);
    if (k && !has_data(fw_lens_type(cam))) {          /* no lens data: SR focal length from the profile (S, M and A) */
        if (am_prof[k - 1u].kind != K_A) put(cam, AV_ID, 0);   /* aperture back to the max aperture */
        s = store_of(cam);
        if (s) fw_foc_set(s, nearest(am_prof[k - 1u].mm));
    } else if (k) {
        put(cam, AV_ID, lens_id(cam));                /* lens with data (Sigma, Tamron ...): remember which lens */
    }
    name_mark();
    return 1;
}
__attribute__((noinline)) u32 am_val(void *cam)
{
    u32 f;
    if (!active(cam)) return 0xFFFFFFFFu;
    f = live_f10(cam);
    return f ? f : 0xFFFFFFFFu;
}
__attribute__((noinline)) u32 am_scr(u32 scr)
{
    void *cam = scr ? (void *)RD32(scr + 0xB4u) : (void *)0;
    return active(cam) ? live_f10(cam) : 0u;
}
__attribute__((noinline)) u32 am_mlr(u32 romtype, u32 prog) { return romtype <= LENS_MAX && prog >= 9u && prog <= 0x12u; }
__attribute__((noinline)) u32 am_mlg(void *cam) { return (u32)active(cam); }
/* LV text appender: " <name>" for NAME_MS after a step, for the profile that fits the current context */
__attribute__((noinline)) char *am_text(char *o)
{
    void *cam = fw_cam();
    u32 k, i, b = base(), now = now_ms(), lt;
    if (b) {                                          /* LV (re)started: show the current lens for NAME_MS */
        u32 last = RD32(b + LVSLOT);
        if (last == 0u || now - (last & ~1u) > 1500u) WR32(b + TSLOT, now | 1u);
        WR32(b + LVSLOT, now | 1u);
    }
    if (!cam || !name_fresh()) return o;
    lt = fw_lens_type(cam);
    if (has_data(lt)) k = prof_ok_sig(get_prof(cam), get_av(cam), lens_id(cam), lt);
    else {
        int noa = mode_noa(fw_mode(cam));
        k = prof_ok(get_prof(cam), noa, fw_set_cur(cam, FOCAL_ID) & 0xFFu);
    }
    if (!k) return o;
    *o++ = ' ';
    for (i = 0; i < 24u && am_prof[k - 1u].name[i]; i++) {
        char c = am_prof[k - 1u].name[i];
        *o++ = (c >= 0x20 && c <= 0x7E) ? c : ' ';
    }
    return o;
}

/* ---- Av exposure for S lenses (port of MLAV) ---- */
static u32 cap_obj(void)
{
    u32 c;
    if (!(RD32(APP_GRD) & 1u)) return 0;
    c = RD32(APP + 0x18u);
    return ptr_ok(c) ? c : 0u;
}
__attribute__((noinline)) u32 am_prof_delta(void)
{
    void *cam = fw_cam();
    u32 k, s, pf;
    if (!cam) return 0;
    k = live_prof(cam);
    if (!k || am_prof[k - 1u].kind != K_S) return 0;
    pf = am_prof[k - 1u].f10;
    s = get_av(cam);
    if (pf < 10u || !av_f10(s)) return 0;
    return s > f10_av(pf) ? s - f10_av(pf) : 0u;
}
static int static_ok(u32 ae, u32 ctx)
{
    if (RD8(ae + 0xC3u) != 1u || RD8(ae + 0xB5u) != 0u || (RD8(ae + 0xB6u) == 0u && RD8(ae + 0xB7u) == 0u)) return 0;
    if (RD16(ctx + 0x68u) != 9u || (fw_item(CAM_STATE, 0) & 0xFFFFu) != 0xAu) return 0;
    if (RD8(ae + 0x85u) != 0u || RD8(ae + 0xA3u) != 0u) return 0;
    return 1;
}
static int stop_busy(u32 cap, u32 b)
{
    u32 now = now_ms(), h;
    if (RD32(cap + CAP_REQ) & REQ_STOP) { WR32(b + S_HOLD, now | 1u); return 1; }
    h = RD32(b + S_HOLD);
    return h != 0u && now - (h & ~1u) < HOLD_MS;
}
__attribute__((noinline)) u32 am_delta(u32 ae)
{
    u32 prog, ctx, cap, b;
    if (!ptr_ok(ae)) return 0;
    prog = RD32(ae + 0x14u); ctx = RD32(ae + 0x1Cu);
    if (!ptr_ok(prog) || !ptr_ok(ctx) || RD32(prog + 4u) != ae || RD32(prog + 0xCu) != ctx) return 0;
    if (!static_ok(ae, ctx)) return 0;
    if (!(b = base()) || !(cap = cap_obj()) || stop_busy(cap, b)) return 0;
    return am_prof_delta();
}
__attribute__((noinline)) s32 am_avt(u32 prog, s32 avref, u32 mode)
{
    u32 ae, d = 0, b;
    s32 v;
    if (!ptr_ok(prog)) return avref;
    ae = RD32(prog + 4u);
    if (ptr_ok(ae) && RD32(ae + 0x14u) == prog) d = am_delta(ae);
    if (mode == 0u && (b = base()) != 0u) WR32(b + S_PEND, d ? (ae | 1u) : 0u);
    if (!d) return avref;
    v = avref + (s32)d;
    return v > 0xFF ? 0xFF : v;
}
__attribute__((noinline)) u32 am_lever(u32 ae, u32 code, u32 ret)
{
    u32 b = base(), dec, ctx = ptr_ok(ae) ? RD32(ae + 0x1Cu) : 0u, tv;
    u32 av = code == 9u && ptr_ok(ctx) && (fw_item(CAM_STATE, 0) & 0xFFFFu) == 0xAu;
    if (ret == RET_NORM) {
        dec = av && b && RD32(b + S_PEND) == (ae | 1u);
        if (b) {
            WR32(b + S_COMMIT, dec ? (ae | 1u) : 0u);
            WR32(b + S_PEND, 0u);
            tv = ptr_ok(ctx) ? (RD16(ctx + 0x22u) & 0xFFu) : 0xFFu;
            if (dec) { WR32(b + S_S, ae | 1u); WR32(b + S_TV, (RD32(b + S_TV) & 0xFF00u) | tv); }
            else { WR32(b + S_U, ae | 1u); WR32(b + S_TV, (RD32(b + S_TV) & 0xFFu) | (tv << 8) | 0x10000u); }
        }
    } else {
        dec = av && b && RD32(b + S_COMMIT) == (ae | 1u);
    }
    return code == 0x11u || dec;
}
__attribute__((noinline)) u32 am_prv(u32 ae, u32 v)
{
    u32 b, ctx;
    if (!v || !ptr_ok(ae) || RD8(ae + 0xC3u) != 1u || RD8(ae + 0xB5u) != 0u) return v;
    ctx = RD32(ae + 0x1Cu);
    if (!ptr_ok(ctx) || RD16(ctx + 0x68u) == 0x11u) return v;
    b = base();
    return (b && RD32(b + S_COMMIT) == (ae | 1u)) ? 0u : v;
}
__attribute__((noinline)) u32 am_shot(u32 cobj, u32 sb, u32 lever, u32 tv)
{
    u32 b = base(), ae, ctx, cfg, cap, t;
    if (lever != 0u || !sb || !ptr_ok(cobj)) return lever;
    ae = RD32(cobj + 0x54u);
    if (!ptr_ok(ae)) return lever;
    ctx = RD32(ae + 0x1Cu);
    if (!ptr_ok(ctx) || !static_ok(ae, ctx)) return lever;
    cfg = fw_cfgobj();
    if (!ptr_ok(cfg) || RD8(cfg + 0x20u) != 0u || fw_capab(cfg, 0x79u) != 0u) return lever;
    if (!(cap = cap_obj()) || (RD32(cap + CAP_REQ) & REQ_STOP) != 0u) return lever;
    if (!am_prof_delta() || !b) return lever;
    t = RD32(b + S_TV);
    if (RD32(b + S_S) != (ae | 1u) || (t & 0xFFu) != (tv & 0xFFu)) return lever;
    if (RD32(b + S_U) == (ae | 1u) && ((t >> 8) & 0xFFu) == (tv & 0xFFu) && (t & 0x10000u)) return lever;
    return fw_lvfree(ae);
}

/* ---- EXIF (writer task): values from the shot's settings snapshot ---- */
static int blk_ok(u32 prov, u32 off)
{
    u32 o, vt;
    o = RD32(prov + off);
    if (!ptr_ok(o)) return 0;
    vt = RD32(o);
    return (vt & 3u) == 0 && vt >= 0x02000000u && vt < 0x02C00000u;
}
/* snapshot of a real shot (StoreImage container, source not 2/3) or 0; *lt = lens type */
__attribute__((noinline)) static u32 shot_snap(u32 prov, u32 which, u32 *lt, u32 *id)
{
    u32 ctr, info, shot, snap;
    s32 src;
    if (!ptr_ok(prov)) return 0;
    ctr = RD32(prov + 4u);
    if (!ptr_ok(ctr) || ctr < 0x40000420u || RD32(ctr - 0x420u) != SI_VT) return 0;
    info = RD32(ctr + 4u);                               /* 0x02808EF4 */
    if (!ptr_ok(info)) return 0;
    src = (s32)(signed char)RD8(info + 0x137u);         /* 0x028094D4 */
    if (src == 2 || src == 3) return 0;
    if (which) {                                         /* MakerNote provider (init 0x025BFBC8): shot at +0x60 */
        shot = RD32(prov + 0x60u); snap = shot + 0x1160u;
        if (!ptr_ok(shot)) return 0;
    } else {                                             /* EXIF provider (init 0x0281960C): shot +8, snapshot +0xC */
        shot = RD32(prov + 8u); snap = RD32(prov + 0xCu);
        if (!ptr_ok(shot) || snap != shot + 0x1160u) return 0;
    }
    *lt = RD8(shot + 0x61u) & 0xFu;                      /* lens data at shot+0x60: item 1 = lens type */
    *id = RD8(shot + 0x65u);                             /* item 0xD low byte = lens ID */
    return snap;
}
/* profile for this image: lens without lens data, kind fitting the shot's mode, focal matching the SR setting */
__attribute__((noinline)) static u32 shot_prof(u32 prov, u32 which, u32 *snap_out)
{
    u32 lt = 0xF, id = 0, snap = shot_snap(prov, which, &lt, &id), m;
    if (!snap || !blk_ok(prov, which ? 0x18u : 0x14u)) return 0;
    *snap_out = snap;
    if (has_data(lt)) return prof_ok_sig(fw_snap_get(snap, PROF_ID) & 0xFFu, fw_snap_get(snap, AV_ID) & 0xFFu, id, lt);
    m = which ? am_mn_mode(prov) : fw_exif_mode(prov);
    return prof_ok(fw_snap_get(snap, PROF_ID) & 0xFFu, mode_noa(m), fw_snap_get(snap, FOCAL_ID) & 0xFFu);
}
/* F*10 for the image (S/M context), 0 = leave */
__attribute__((noinline)) static u32 shot_f10(u32 prov, u32 which)
{
    u32 lt = 0xF, id = 0, snap = shot_snap(prov, which, &lt, &id), m, k, av;
    if (!snap || lt > LENS_MAX || !blk_ok(prov, which ? 0x18u : 0x14u)) return 0;
    m = which ? am_mn_mode(prov) : fw_exif_mode(prov);
    if (!mode_noa(m)) return 0;
    k = prof_ok(fw_snap_get(snap, PROF_ID) & 0xFFu, 1, fw_snap_get(snap, FOCAL_ID) & 0xFFu);
    return eff_f10(fw_snap_get(snap, AV_ID) & 0xFFu, pf_of(k), &av);
}
__attribute__((noinline)) int am_exif(u32 prov, u32 tag)
{
    int r = fw_exif_orig(prov, tag);
    u32 id, f, k, snap = 0, i;
    if (!ptr_ok(tag)) return r;
    id = RD16(tag + 4u);
    if (id == TAG_FNUM) {
        if (!ptr_ok(RD32(tag + 0x10u))) return r;
        f = shot_f10(prov, 0);
        if (f) { fw_tag_word(tag, 0, f); fw_tag_word(tag, 1, 10u); }
        return r;
    }
    if (id != TAG_MODEL && id != TAG_FL && id != TAG_FL35) return r;
    k = shot_prof(prov, 0, &snap);
    if (id == TAG_MODEL) {
        char buf[MODEL_N + 3u];
        for (i = 0; i < sizeof(buf); i++) buf[i] = 0;
        if (k)
            for (i = 0; i < 31u && am_prof[k - 1u].name[i]; i++) {
                char c = am_prof[k - 1u].name[i];
                buf[i] = (c >= 0x20 && c <= 0x7E) ? c : '_';
            }
        if (RD32(tag + 0x10u) != 0u) fw_tag_copy(tag, buf, MODEL_N);
        return 1;
    }
    if (!k || am_prof[k - 1u].kind == K_A) return r;    /* A lenses: name only */
    if (id == TAG_FL) {
        if (!ptr_ok(RD32(tag + 0x10u))) return r;
        fw_tag_word(tag, 0, am_prof[k - 1u].mm); fw_tag_word(tag, 1, 1u);
    } else {
        fw_tag_half(tag, 0, (am_prof[k - 1u].mm * 3u) >> 1);
    }
    return r;
}
__attribute__((noinline)) void am_push(u32 list, u32 tag)
{
    u32 obj;
    fw_push_back(list, tag);
    obj = fw_tag_alloc(0x18u);
    if (!obj) return;
    fw_tag_ascii(obj, TAG_MODEL, 2u, MODEL_N, 0);
    if (RD32(obj + 0x10u) == 0u) { fw_tag_delete(obj); return; }
    fw_push_back(list, obj);
}
__attribute__((noinline)) void am_mn(u32 prov, u32 tag)
{
    u32 f, b;
    fw_mn_fnum(prov, tag);
    if (!ptr_ok(tag)) return;
    b = RD32(tag + 0x10u);
    if (b && ((b & 1u) || b < 0x40000000u || b >= 0x7FF00000u)) return;
    f = shot_f10(prov, 1);
    if (f) fw_tag_half(tag, 0, f);
}
__attribute__((noinline)) int am_mnfl(u32 prov, u32 tag)
{
    int r = fw_mn_focal(prov, tag);
    u32 snap = 0, k;
    if (!ptr_ok(tag)) return r;
    k = shot_prof(prov, 1, &snap);
    if (k && am_prof[k - 1u].kind != K_A) fw_tag_word(tag, 0, am_prof[k - 1u].mm * 100u);
    return r;
}

__asm__(".section .text.entry,\"ax\",%progbits\n"
        ".arm\n"
        ".global am_entry\n"
        "am_entry:\n"
        "    b     s_rear_av\n"      /* +0x00 0x0252BB78 */
        "    b     s_rear_m\n"       /* +0x04 0x0252BB90 */
        "    b     s_front\n"        /* +0x08 0x0252BCB4 */
        "    bx    lr\n"             /* +0x0C (unused) */
        "    b     s_val\n"          /* +0x10 0x026E7B0C */
        "    b     s_lv\n"           /* +0x14 0x0231354C (bl) */
        "    b     s_st\n"           /* +0x18 0x0236B364 */
        "    b     s_mlr\n"          /* +0x1C 0x0250D3D8 */
        "    b     s_mlg1\n"         /* +0x20 0x026E6D10 */
        "    b     s_mlg2\n"         /* +0x24 0x026E6BC4 */
        "    b     s_mlg3\n"         /* +0x28 0x026E6E1C */
        "    b     am_text\n"        /* +0x2C LV text appender */
        "    b     am_exif\n"        /* +0x30 0x0281A53C */
        "    b     am_mn\n"          /* +0x34 0x025BF3D8 (bl) */
        "    b     s_havt\n"         /* +0x38 0x024FC7F0 (bl) */
        "    b     s_havl\n"         /* +0x3C 0x024E5C7C */
        "    b     s_havp\n"         /* +0x40 0x02624EA0 (bl) */
        "    b     s_shot\n"         /* +0x44 0x02626BCC (bl) */
        "    b     am_push\n"        /* +0x48 tag-list push sites (bl) */
        "    b     am_mnfl\n"        /* +0x4C 0x025BF438 (bl) */
        "s_rear_av:\n"
        "    cmp   r6, #5\n"
        "    beq   fw_dial_done\n"
        "    ldr   r0, [sp, #4]\n"
        "    bl    am_rear\n"
        "    b     fw_dial_done\n"
        "s_rear_m:\n"
        "    cmp   r0, #1\n"
        "    beq   fw_dial_tv\n"
        "    ldr   r0, [sp, #4]\n"
        "    bl    am_rear\n"
        "    b     fw_dial_done\n"
        "s_front:\n"                 /* instead of 'ldr r0,[sp,#0x10]' at the start of the front-dial part; [sp+8] = steps */
        "    mov   r0, r4\n"
        "    ldr   r1, [sp, #8]\n"
        "    bl    am_front\n"
        "    cmp   r0, #0\n"
        "    bne   fw_front_done\n"
        "    ldr   r0, [sp, #0x10]\n"
        "    b     fw_front_cont\n"
        "s_val:\n"
        "    push  {r0, lr}\n"
        "    bl    am_val\n"
        "    cmn   r0, #1\n"
        "    popne {r1, pc}\n"
        "    pop   {r0, lr}\n"
        "    push  {r4, r5, r6, lr}\n"
        "    b     fw_val_cont\n"
        "s_lv:\n"
        "    cmp   r6, #0\n"
        "    bxne  lr\n"
        "    push  {r0, r1, r2, r3, ip, lr}\n"
        "    mov   r0, r4\n"
        "    bl    am_scr\n"
        "    cmp   r0, #0\n"
        "    pop   {r0, r1, r2, r3, ip, pc}\n"
        "s_st:\n"
        "    mov   r0, r4\n"
        "    bl    am_scr\n"
        "    mov   r1, r0\n"
        "    b     fw_st_cont\n"
        "s_mlr:\n"
        "    mov   r0, sl\n"
        "    mov   r1, r6\n"
        "    bl    am_mlr\n"
        "    cmp   r0, #0\n"
        "    moveq fp, #1\n"
        "    b     fw_mlr_cont\n"
        "s_mlg1:\n"
        "    push  {r0, r1, r2, r3, ip, lr}\n"
        "    bl    am_mlg\n"
        "    cmp   r0, #0\n"
        "    pop   {r0, r1, r2, r3, ip, lr}\n"
        "    movne r0, #0\n"
        "    bxne  lr\n"
        "    push  {r4, r5, r6, r7, r8, lr}\n"
        "    b     fw_mlg1_cont\n"
        "s_mlg2:\n"
        "    push  {r0, r1, r2, r3, ip, lr}\n"
        "    bl    am_mlg\n"
        "    cmp   r0, #0\n"
        "    pop   {r0, r1, r2, r3, ip, lr}\n"
        "    movne r0, #0\n"
        "    bxne  lr\n"
        "    push  {r4, r5, r6, r7, r8, lr}\n"
        "    b     fw_mlg2_cont\n"
        "s_mlg3:\n"
        "    mov   r0, r7\n"
        "    bl    am_mlg\n"
        "    cmp   r0, #0\n"
        "    bne   fw_mlg3_free\n"
        "    mov   r0, #1\n"
        "    b     fw_mlg3_cont\n"
        "s_havt:\n"
        "    push  {r0, r1, r2, r3, ip, lr}\n"
        "    mov   r0, r4\n"
        "    mov   r1, r5\n"
        "    mov   r2, r6\n"
        "    bl    am_avt\n"
        "    mov   r5, r0\n"
        "    pop   {r0, r1, r2, r3, ip, lr}\n"
        "    cmp   r6, #1\n"
        "    bx    lr\n"
        "s_havl:\n"
        "    mov   r1, r0\n"
        "    mov   r0, r4\n"
        "    ldr   r2, [sp, #0x14]\n"
        "    bl    am_lever\n"
        "    cmp   r0, #0\n"
        "    bne   fw_avl_free\n"
        "    b     fw_avl_zero\n"
        "s_havp:\n"
        "    push  {r4, lr}\n"
        "    mov   r4, r0\n"
        "    bl    fw_lever_get\n"
        "    mov   r1, r0\n"
        "    mov   r0, r4\n"
        "    bl    am_prv\n"
        "    pop   {r4, pc}\n"
        "s_shot:\n"
        "    push  {r0, r1, r2, lr}\n"
        "    mov   r0, r4\n"
        "    mov   r2, r3\n"
        "    ldr   r3, [sp, #0x1C]\n"
        "    bl    am_shot\n"
        "    mov   r3, r0\n"
        "    pop   {r0, r1, r2, lr}\n"
        "    b     fw_shot_kmd\n"
        ".global fw_exif_orig\n"
        "fw_exif_orig:\n"
        "    push  {r4, r5, r6, lr}\n"
        "    b     fw_exif_cont\n"
        ".global am_mn_mode\n"
        "am_mn_mode:\n"
        "    push  {r4, lr}\n"
        "    ldr   r0, [r0, #0x18]\n"
        "    ldr   r1, [r0]\n"
        "    ldr   r2, [r1, #8]\n"
        "    mov   r1, #0\n"
        "    blx   r2\n"
        "    and   r0, r0, #0xff\n"
        "    pop   {r4, pc}\n"
        ".text\n");
