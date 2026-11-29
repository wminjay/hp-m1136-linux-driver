/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_CORE_H
#define M1136_TWAIN_CORE_H
#include <stddef.h>
#include <stdint.h>

/* Windows TWAIN 1.9 public layout. Pointer fields follow the compiling target;
 * Id stays uint32 even on a 64-bit test host. All public structures pack at 2.
 */
#pragma pack(push,2)
struct tw_fix { int16_t whole; uint16_t fraction; };
struct tw_version { uint16_t major,minor,language,country; char info[34]; };
struct tw_identity { uint32_t id; struct tw_version version; uint16_t protocol_major,protocol_minor;
    uint32_t groups; char manufacturer[34],family[34],product[34]; };
struct tw_status { uint16_t condition,reserved; };
struct tw_ui { uint16_t show_ui,modal_ui; void *parent; };
struct tw_event { void *event; uint16_t message; };
struct tw_pending { uint16_t count; uint32_t eoj; };
struct tw_setup_memory { uint32_t minimum,maximum,preferred; };
struct tw_setup_file { char name[256]; uint16_t format; int16_t volume; };
struct tw_memory { uint32_t flags,length; void *data; };
struct tw_image_memory { uint16_t compression; uint32_t bytes_per_row,columns,rows,x_offset,y_offset,bytes_written;
    struct tw_memory memory; };
struct tw_image_info { struct tw_fix x_dpi,y_dpi; int32_t width,height; int16_t samples,bits[8],bits_per_pixel;
    uint16_t planar; int16_t pixel_type; uint16_t compression; };
struct tw_frame { struct tw_fix left,top,right,bottom; };
struct tw_image_layout { struct tw_frame frame; uint32_t document,page,number; };
struct tw_capability { uint16_t cap,container; void *handle; };
struct tw_onevalue { uint16_t type; uint32_t item; };
struct tw_element8 { uint8_t index,red,green,blue; };
struct tw_palette8 { uint16_t count,type; struct tw_element8 colors[256]; };
#pragma pack(pop)

/* LLP64 Windows keeps Id/lengths at 32 bits while handles and pointers widen.
 * Check both front ends, including the separately linked capture variant. */
_Static_assert(sizeof(void *)==4 || sizeof(void *)==8,"TWAIN pointer width");
_Static_assert(sizeof(struct tw_identity)==156 && sizeof(((struct tw_identity *)0)->id)==4,"TWAIN identity ABI");
_Static_assert(sizeof(struct tw_status)==4 && sizeof(struct tw_pending)==6,"TWAIN status/pending ABI");
_Static_assert(sizeof(struct tw_setup_memory)==12 && sizeof(struct tw_setup_file)==260,"TWAIN setup ABI");
_Static_assert(sizeof(struct tw_ui)==4+sizeof(void *) && offsetof(struct tw_ui,parent)==4,"TWAIN UI ABI");
_Static_assert(sizeof(struct tw_event)==2+sizeof(void *) && offsetof(struct tw_event,message)==sizeof(void *),"TWAIN event ABI");
_Static_assert(sizeof(struct tw_memory)==8+sizeof(void *) && offsetof(struct tw_memory,data)==8,"TWAIN memory ABI");
_Static_assert(sizeof(struct tw_image_memory)==34+sizeof(void *) && offsetof(struct tw_image_memory,memory)==26,"TWAIN image memory ABI");
_Static_assert(sizeof(struct tw_capability)==4+sizeof(void *) && offsetof(struct tw_capability,handle)==4,"TWAIN capability ABI");
_Static_assert(sizeof(struct tw_onevalue)==6 && sizeof(struct tw_image_info)==42,"TWAIN value/image ABI");
_Static_assert(sizeof(struct tw_frame)==16 && sizeof(struct tw_image_layout)==28,"TWAIN layout ABI");
_Static_assert(sizeof(struct tw_element8)==4 && sizeof(struct tw_palette8)==1028 &&
    offsetof(struct tw_palette8,colors)==4,"TWAIN palette ABI");
_Static_assert(offsetof(struct tw_identity,groups)==50 && offsetof(struct tw_setup_file,format)==256 &&
    offsetof(struct tw_setup_file,volume)==258,"TWAIN fixed field offsets");

enum { TWC_SUCCESS=0,TWC_FAILURE=1,TWC_CANCEL=3,TWC_DSEVENT=4,TWC_NOTDSEVENT=5,TWC_XFERDONE=6 };
enum { TWC_CC_SUCCESS=0,TWC_CC_LOWMEMORY=2,TWC_CC_NODS=3,TWC_CC_MAXCONNECTIONS=4,
    TWC_CC_OPERATIONERROR=5,TWC_CC_BADCAP=6,TWC_CC_BADPROTOCOL=9,TWC_CC_BADVALUE=10,TWC_CC_SEQERROR=11,
    TWC_CC_CAPUNSUPPORTED=13,TWC_CC_CAPBADOPERATION=14,TWC_CC_FILEWRITEERROR=22 };
enum { TWC_CONTROL=1,TWC_IMAGE=2,TWC_CAPABILITY=1,TWC_EVENT=2,TWC_IDENTITY=3,TWC_PENDING=5,
    TWC_SETUP_MEMORY=6,TWC_SETUP_FILE=7,TWC_STATUS=8,TWC_UI=9,TWC_XFERGROUP=10,TWC_IMAGE_INFO=0x101,TWC_IMAGE_LAYOUT=0x102,TWC_IMAGE_MEMORY=0x103,TWC_IMAGE_NATIVE=0x104,TWC_IMAGE_FILE=0x105,TWC_PALETTE8=0x10a };
enum { TWC_GET=1,TWC_GETCURRENT=2,TWC_GETDEFAULT=3,TWC_SET=6,TWC_RESET=7,TWC_QUERYSUPPORT=8,
    TWC_OPENDS=0x401,TWC_CLOSEDS=0x402,TWC_DISABLEDS=0x501,TWC_ENABLEDS=0x502,
    TWC_PROCESSEVENT=0x601,TWC_ENDXFER=0x701,TWC_XFERREADY=0x101 };
enum { TWC_MIN_BUFFER=16384,TWC_MAX_PAGE=64*1024*1024,TWC_ACQUIRE_CANCEL=65535 };
enum { TWC_FILE_UNCERTAIN=65534 };

/* Immutable top-down BW1, Gray8, interleaved RGB24 or palette index8 (type3).
 * Type3 requires an attached source-owned actual1..256 color palette.
 * BW1 is MSB-first
 * with canonical 0 black/1 white and four-byte-aligned rows. A producer may
 * attach a source-owned display palette with tw_source_attach_palette.
 * The index bytes and this page ABI stay unchanged. The producer owns
 * pixels and padding until release returns zero. No invented/blank image.
 * Failed acquisition must leave data/lease NULL; otherwise ownership is
 * unresolved and the source quarantines the result, never reads/retries it.
 */
struct tw_page { const unsigned char *data; void *lease; uint32_t bytes,width,height,stride,x_dpi,y_dpi; uint16_t pixel_type; };
/* Private BGR+reserved palette; not the packed TW_PALETTE8 public structure. */
struct tw_palette {uint32_t count;unsigned char colors[256][4];};
/* Private pending-page storage. The source owns accepted page leases and an
 * inline palette copy; the provider lends the slots until all pages retire. */
struct tw_page_slot {struct tw_page page;struct tw_palette palette;};
/* Private system reservation snapshot. Only the first reserved/2 and last
 * reserved-reserved/2 slots carry BGR+reserved colors. reserved is 0..256. */
struct tw_palette_system {uint32_t reserved;unsigned char colors[256][4];};
struct tw_palette_system_backend {
    void *context;
    uint16_t (*read)(void *,struct tw_palette_system *);
};
/* Optional serialized MEMORY progress/cancel observers for a UI adapter.
 * callbacks must return normally and must not reenter public source entry or
 * mutate the source/page. cancelled is checked before each row, progress after
 * copying each row. A cancel raised by the final progress report does not
 * replace the acquired XFERDONE result. context stays valid for source life. */
struct tw_memory_control {
    void *context;
    int (*cancelled)(void *);
    void (*progress)(void *,uint32_t rows,uint32_t total);
};
/* Optional original-style DSM/event adapter. Notification identities are
 * stable stack copies for the synchronous call. notify returns the DSM's
 * TWRC; settings_event is tried before progress_event. These callbacks may
 * dispatch serialized, same-thread application/UI reentry into the source.
 * Acquisition/release/storage callbacks retain their no-reentry contract. */
struct tw_event_backend {
    void *context;
    uint16_t (*notify)(void *,const struct tw_identity *,const struct tw_identity *,uint16_t);
    int (*settings_event)(void *,const void *);
    int (*progress_event)(void *,const void *);
};
struct tw_source;
enum { TWC_SETTINGS_PREVIEW=1,TWC_SETTINGS_ACCEPT=2,TWC_SETTINGS_CANCEL=3,TWC_SETTINGS_REGION=4,TWC_SETTINGS_EDIT=5,TWC_SETTINGS_SELECT=6 };
/* Private modeless settings adapter. Callbacks run under the application's
 * normal DS entry/module lifetime. open/complete reject public reentry. Native
 * procedures may update documented idle settings metadata under callback_busy;
 * acquisition/transfer/DSM actions queue commands. They must never call DSM
 * or destroy themselves from a native procedure.
 * command invokes serialized adapter actions and guards any OS dispatch.
 * complete borrows the held result and any finite pending pages only for the
 * callback; preview copies retained pixels/palettes before returning. It must
 * not release these pages or change their queue/ownership metadata.
 */
struct tw_settings_backend {
    void *context;
    uint16_t (*open)(void *,struct tw_source *,void *parent);
    uint16_t (*command)(void *,struct tw_source *,uint16_t);
    uint16_t (*complete)(void *,struct tw_source *,uint16_t,uint16_t);
};
/* Optional serialized bridge from retained UI masters to public transfers.
 * count excludes a page already taken. take transfers one independent lease
 * and its palette, consuming the first master only after successful rendering.
 * Errors leave the queue intact unless ownership is explicitly UNCERTAIN.
 * info describes the first master without rendering, allocating or consuming
 * it. release retires only taken leases; clear retires remaining masters. Neither
 * callback may reenter Source. This is a software adapter, not an ADF claim. */
struct tw_preview_backend {
    void *context;
    uint16_t (*count)(void *,uint32_t *);
    uint16_t (*take)(void *,const struct tw_source *,struct tw_page *,struct tw_palette *,struct tw_palette8 caches[4]);
    int (*release)(void *,const struct tw_page *);
    uint16_t (*clear)(void *);
    uint16_t (*info)(void *,const struct tw_source *,struct tw_image_info *);
};
/* Private asynchronous acquisition. start snapshots the idle source and
 * returns only after worker ownership is known. collect mode0 polls, mode1
 * requests cooperative cancel and waits, mode2 waits for completion. A known
 * live worker returns PENDING without abandoning it. UNCERTAIN forbids retry.
 * A settled result borrows an immutable worker Source snapshot until finish
 * or the next start; page/palette/pending-page metadata and caches publish.
 * finish runs after
 * page/worker settlement and retires the backend's remaining lifetime guard;
 * it is idempotent with no job and must retain unknown ownership on failure.
 * No application-thread reentry
 * or mutation of the live source is allowed inside these callbacks. */
enum { TWC_ASYNC_PENDING=65533,TWC_ASYNC_UNCERTAIN=65534 };
struct tw_async_backend {
    void *context;
    uint16_t (*start)(void *,const struct tw_source *,void *parent);
    uint16_t (*collect)(void *,int mode,const struct tw_source **);
    uint16_t (*finish)(void *);
};
/* Serialized application-side receipt of independently owned worker pages.
 * receive mode0 polls; mode2 may wait boundedly for a page/metadata change.
 * byte_room0 requests metadata only. SUCCESS transfers at most one page,
 * fitting byte_room; waiting counts pages still owned by the backend. Images
 * have consecutive sequences starting1. revision is monotonic metadata and
 * may repeat with identical flags. ended is the protocol EndJob flag, separate
 * from the worker join performed by async.collect. PENDING transfers nothing.
 * discard runs only after worker settlement, retires backend-owned queued
 * pages and retains unknown releases without retry. No Source reentry.
 * Streaming async.collect snapshots must have no page or finite pending list;
 * those leases cross this receipt interface exactly once instead. */
struct tw_stream_update {
    struct tw_page_slot image;
    uint32_t owner,session,generation,revision,image_sequence,waiting,blocked_bytes;
    uint16_t has_page,more_pages,ended;
    /* Optional coherent global ColorRes caches, before later palette edits.
     * Serial is the latest published image, independent of the popped image.
     * Repeated serials do not overwrite caches copied from a joined snapshot. */
    uint32_t cache_sequence;
    uint16_t cache_valid;
    struct tw_palette8 palette8[4];
};
struct tw_stream_backend {
    void *context;
    uint16_t (*receive)(void *,int mode,uint32_t byte_room,uint32_t after_revision,struct tw_stream_update *);
    uint16_t (*discard)(void *);
};
struct tw_acquire_control {
    void *context;int (*cancelled)(void *);
    /* Optional worker-safe progress sink with its own immutable context.
     * It must not read or mutate the live application Source. */
    void *progress_context;void (*progress)(void *,uint16_t,uint32_t,uint32_t);
};
struct tw_window_backend {void *context;uint16_t (*close)(void *);};
enum { TWC_PALETTE_DEFAULT=0,TWC_PALETTE_SYSTEM=1,TWC_PALETTE_WEB=2,TWC_PALETTE_PREVIEW=3 };
struct tw_backend {
    void *context;
    uint16_t (*acquire)(void *,struct tw_page *);
    int (*release)(void *,const struct tw_page *);
    int (*is_event)(void *,const void *);
    void *(*allocate)(void *,uint32_t);
    void *(*lock)(void *,void *);
    void (*unlock)(void *,void *);
    void (*free)(void *,void *);
};
/* Optional legacy file-transfer adapter. prepare implements the original
 * create/truncate-on-SET behavior; temporary creates an empty temporary file.
 * Returned paths are UTF-16 and terminated within 260 units. write saves an
 * uncompressed 24-bit BMP irrespective of SetupFile.Format, as in the original.
 * TWC_FILE_UNCERTAIN latches unresolved resource release; never retry it.
 */
struct tw_file_backend {
    void *context;
    uint16_t (*prepare)(void *,const char *,uint16_t *);
    uint16_t (*temporary)(void *,uint16_t *);
    uint16_t (*write)(void *,const uint16_t *,const struct tw_page *);
};
/* A fixed reviewed acquisition profile, not discovered hardware capabilities.
 * Configured format/DPI must match the acquired snapshot. Other settings and
 * complete original capability negotiation remain separate work.
 */
struct tw_profile { uint16_t pixel_type,x_dpi,y_dpi; };
struct tw_rect_mils { uint32_t left,top,right,bottom; };
struct tw_scan_request {
    uint32_t dpi,pixel_type,top,left,bottom,right,frame_capacity,source_capacity,pixel_capacity;
    int16_t brightness;
    uint16_t xfer_mech;
    uint32_t output_dpi; /* Selected DPI; dpi above is the physical request. */
    int32_t contrast; /* Private normalized edit, not ICAP_CONTRAST. */
};
struct te_record {uint32_t kind;int32_t value;};
struct te_list {uint32_t count;struct te_record records[32];};
struct tw_source {
    struct tw_identity identity;
    struct tw_backend backend;
    struct tw_profile profile;
    struct tw_page page;
    uint32_t owner,row;
    uint16_t state,condition,held,uncertain,ready_event,done;
    int16_t xfer_count;
    uint16_t configurable,xfer_mech;
    struct tw_profile defaults;
    struct tw_rect_mils scan_roi;
    struct tw_file_backend file_backend;
    uint16_t file_enabled,file_setup_format,file_path[260];
    /* Configurable providers expose the original six ICAP_UNITS values.
     * ROI remains in physical thousandths (raw signed32 bits after a Size
     * commit); display/SET conversions retain
     * the acquired source's legacy mapping, including unsupported 4/5 layout.
     */
    uint16_t units;
    /* Original BITDEPTH is separate from pixel type: SET 8 leaves the pixel
     * type alone; SET 24 forces RGB but leaves the bit-depth slot alone. */
    uint16_t bit_depth;
    int16_t brightness;
    /* Unspecified unit-container requests use the current process executable
     * heuristic. Explicit ENUMERATION/ONEVALUE requests override it. */
    uint16_t units_default_container;
    /* The original refreshes these only on initialization and unit SET/RESET,
     * including a failed unit SET. Resolution changes leave them cached. */
    uint32_t physical_width,physical_height;
    int32_t contrast;
    uint16_t acquiring;
    struct tw_palette palette;
    /* Public GET uses independent persistent caches, never the held page.
     * Zero until first EnableDS; then initialized even on a sequence failure.
     * Actual preview/UI and full SDK bitmap producers remain open. */
    uint32_t palette_selector;
    uint16_t preview_allocated,preview_bits;
    struct tw_palette preview_palette;
    struct tw_palette8 palette8[4];
    struct tw_palette_system_backend palette8_system_backend;
    struct tw_palette_system palette8_system;
    uint16_t palette8_error;
    struct tw_memory_control memory_control;
    size_t (*memory_handle_size)(void *);
    struct tw_event_backend event_backend;
    struct tw_identity application;
    uint32_t session_generation;
    uint16_t close_requested;
    struct tw_async_backend async_backend;
    struct tw_acquire_control acquire_control;
    uint32_t async_generation;
    uint16_t async_pending,async_completed,async_notified,async_wake_seen,async_error;
    uint16_t indicators;
    struct tw_window_backend windows;
    /* Reject public Source reentry during OS window lifecycle calls and
     * MEMORY observers without replacing the outer call's condition. */
    uint16_t callback_busy;
    struct tw_settings_backend settings_backend;
    uint32_t settings_generation;
    uint16_t settings_active,settings_job,settings_cancelled;
    /* Observed shared-source/paper-preview branch facts, supplied only by a
     * serialized adapter. They do not change advertised feeder capabilities. */
    uint16_t settings_shared_source,settings_paper_preview;
    struct tw_preview_backend preview_backend;
    uint16_t preview_active,preview_held,page_exported;
    /* Private quarter turns0..3 plus source-X mirror mask0x4. Selection stays in
     * scanner coordinates. Raw preview workers use identity; the UI renders
     * the selected orientation from its retained immutable original copy. */
    uint16_t orientation;
    struct te_list edits; /* Inline owned records, copied with worker snapshots. */
    /* Independent selected-image metadata. The global default ROI survives
     * selection edits/removal. A worker publishes normalized receiver mils
     * separately from the cropped pixel dimensions, which can round apart. */
    struct tw_rect_mils selected_roi,selected_extent,preview_region;
    uint16_t selected_present,preview_region_valid;
    struct tw_page_slot *pending_pages;
    uint32_t pending_capacity,pending_count,pending_bytes;
    uint16_t pending_unknown,pending_preview;
    /* RESET flushes queued pages but retains the last exported bitmap until
     * ENDXFER or another operation retires the acquisition. It is no longer
     * transferable/countable. Keep its release route and lifetime guard. */
    struct tw_page reset_page;
    uint16_t reset_held,reset_preview_held;
    struct tw_stream_backend stream_backend;
    struct tw_stream_update stream_update;
    uint32_t stream_revision,stream_sequence,stream_waiting,stream_cache_sequence;
    uint16_t stream_active,stream_more,stream_ended,stream_ui_completed;
};

/* Fresh storage only; caller serializes calls. Callbacks must return normally
 * and must not reenter tw_source_entry, except the documented synchronous
 * DSM/event adapter reentry. The documented acquire-attachment
 * and read-only metadata helpers are allowed. Non-null pointers must refer to valid
 * caller-owned buffers. No SEH or hard cancellation. Async/OS acquisition is
 * supplied by the explicitly registered backend, not the portable core.
 */
void tw_source_initialize(struct tw_source *,const struct tw_backend *,struct tw_profile);
/* Pure metadata formatting; does not inspect pixels or transfer ownership. */
uint16_t tw_source_describe_page(const struct tw_page *,struct tw_image_info *);
uint16_t tw_source_entry(struct tw_source *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
/* Fresh state3, once. No allocation/I/O. MEMORY output has four-byte rows;
 * Gray/RGB/Palette copy logical bytes and preserve caller padding. BW copies
 * the complete packed/aligned row. Pointer or HGLOBAL buffers are accepted;
 * HGLOBAL uses backend lock/unlock exactly once per accepted call. Memory
 * owner bits do not select another transfer path. The caller supplies the
 * declared valid buffer capacity. Cancellation returns partial counts and
 * releases the page, or quarantines a failed release without retry. */
int tw_source_enable_memory_control(struct tw_source *,const struct tw_memory_control *);
/* Fresh state3, once. Optional caller-owned storage for extra pages after the
 * acquire callback's ordinary first output. capacity1..65534; no allocation.
 * Storage must be outside Source and remain exclusively available through
 * asynchronous finish/close. Worker snapshots borrow this same storage; live
 * metadata is published only after collect settles the worker.
 * enqueue is acquire-only, after the first page and its palette are valid.
 * Success transfers one distinct lease; rejection leaves it with the caller.
 * Pages match the acquisition profile and share a total64MiB pixel budget.
 * The provider must finish publishing before returning. This finite-result
 * API does not represent an in-progress receiver or advertise an ADF. */
int tw_source_enable_page_queue(struct tw_source *,struct tw_page_slot *,uint32_t);
uint16_t tw_source_enqueue_page(struct tw_source *,const struct tw_page *,const struct tw_palette *);
/* Fresh state3, once. Production frontends register this adapter. Original
 * MSG_PROCESSEVENT is routed before DG/DAT/state and condition reset: 0x108a
 * notifies DSM and returns NOTDSEVENT, preserving TWMessage; consumed dialog
 * events set TWMessage0/DSEVENT, other events preserve it/NOTDSEVENT.
 * Successful no-UI acquisition enters state6. The legacy is_event adapter
 * remains available to portable providers without a registered DSM adapter. */
int tw_source_enable_events(struct tw_source *,const struct tw_event_backend *);
/* Internal UI/worker notification, message XFERREADY0x101 or CLOSEDSREQ0x102.
 * Returns1 only when DSM returns SUCCESS. XFERREADY changes state to6 before
 * notification even when delivery fails. CLOSEDSREQ sets close_requested only
 * on success in the same still-open session. No implicit retry/condition
 * reset, page creation or I/O. Requires an open, settled, non-uncertain source. */
int tw_source_notify(struct tw_source *,uint16_t);
/* Fresh configurable state3 with DSM adapter, once. The production bound
 * provider uses this; portable synchronous providers keep their old path.
 * Completed no-UI work is published on the application thread. Completion
 * messages carry session_generation/async_generation in wParam/lParam.
 * Source must stay alive and loaded until worker ownership is settled. */
int tw_source_enable_async(struct tw_source *,const struct tw_async_backend *);
/* Fresh configurable state3, after async and page-queue registration. Preview
 * retains the settled snapshot path; NoUI/Accept can consume complete pages
 * while the worker runs. The producer must not write the application's finite
 * pending slots. This does not add an ADF capability or allocate storage. */
int tw_source_enable_stream(struct tw_source *,const struct tw_stream_backend *);
int tw_source_enable_windows(struct tw_source *,const struct tw_window_backend *);
uint16_t tw_source_collect_async(struct tw_source *,int mode);
int tw_source_enable_settings(struct tw_source *,const struct tw_settings_backend *);
int tw_source_enable_preview(struct tw_source *,const struct tw_preview_backend *);
/* An adapter whose source mode accepts retained pages may invoke this after
 * Preview settles. The physical M1136 flatbed Accept continues to rescan. */
uint16_t tw_source_accept_preview(struct tw_source *);
uint16_t tw_source_set_settings_mode(struct tw_source *,uint16_t shared_source,uint16_t paper_preview);
/* Serialized adapter-only actions. Preview uses full flatbed150dpi in the
 * worker snapshot, restores the selected ROI and original equal-X/Y restore
 * quirk, and remains state5 without XFERREADY. Accept starts a selected final
 * job; its completed result remains owned until ENDXFER/RESET/close. Cancel
 * settles or retains a live worker before asking DSM to close. */
uint16_t tw_source_settings_scan(struct tw_source *,uint16_t,void *);
uint16_t tw_source_settings_cancel(struct tw_source *);
/* Serialized private metadata. Selection adopts a completed preview while
 * its page is held; the normalized physical extent is retained independently
 * of later ROI edits and pixel/DPI round trips. Clearing selects the global
 * default again. No allocation, pixel access, transfer or notification. */
const struct tw_rect_mils *tw_source_scan_region(const struct tw_source *);
uint16_t tw_source_select_preview(struct tw_source *,const struct tw_rect_mils *);
uint16_t tw_source_clear_selected(struct tw_source *);
/* Serialized internal UI metadata, in physical thousandths of an inch.
 * Valid configurable idle4/5, no held/uncertain page. The region publishes
 * atomically; this is separate from public layout unit/container quirks. */
uint16_t tw_source_set_scan_region(struct tw_source *,const struct tw_rect_mils *);
/* Original Size commits retain signed physical coordinates before Layout GET
 * and scan endpoint conversion. This UI-only setter preserves their raw bits;
 * the public layout SET and ordinary physical controls retain their own
 * validation. Coordinates within +/-1000000, positive extents <=15000mils.
 * A stored selection need not be a valid physical acquisition request. */
uint16_t tw_source_set_scan_size_region(struct tw_source *,const int32_t [4]);
uint16_t tw_source_set_scan_orientation(struct tw_source *,uint16_t);
/* Private owned UI records. Commits inversion, RGB, brightness, ordered
 * sharpen/contrast/saturation and quarter-turn/mirror metadata. The capture
 * provider combines positive output scale with requested DPI in a final-only
 * prepass, then executes spatial/color records in order.
 * Raw te_* record helpers are independent of this provider capability gate. */
uint16_t tw_source_copy_scan_edits(const struct tw_source *,struct te_list *);
uint16_t tw_source_set_scan_edits(struct tw_source *,const struct te_list *);
uint16_t tw_source_set_scan_edit(struct tw_source *,uint32_t,int32_t);
/* Opt-in for a provider that supports BW/Gray/RGB/Palette, eleven output resolutions
 * 75..19200 (physical <=1200), and a flatbed region in thousandths of an inch. Must be configured
 * on fresh initialized state 3. Existing fixed-profile providers stay fixed.
 */
int tw_source_enable_scan_settings(struct tw_source *);
/* Fresh configurable provider only; does not create/open any files. */
int tw_source_enable_file_transfer(struct tw_source *,const struct tw_file_backend *);
/* Immutable request snapshot; no I/O. Preflights implementation memory/row
 * budgets before a provider allocates or touches a device. Pixel dimensions
 * remain device observations, not values inferred from this resource estimate.
 */
uint16_t tw_source_scan_request(const struct tw_source *,struct tw_scan_request *);
/* Internal UI/edit entry. Only configurable, idle state 4/5/6; no acquisition,
 * held or uncertain page. Does not add a TWAIN capability or write a device. */
uint16_t tw_source_set_scan_contrast(struct tw_source *,int32_t);
/* The acquire callback alone may attach metadata to its exact output page.
 * Copy the used palette entries into the source before returning success.
 * NULL clears it. Getter borrows immutable metadata only while that exact
 * page is held; successful release invalidates it. Failed release retains
 * storage but uncertain ownership disables the getter. No public-entry reentry. */
uint16_t tw_source_attach_palette(struct tw_source *,const struct tw_page *,const struct tw_palette *);
const struct tw_palette *tw_source_page_palette(const struct tw_source *,const struct tw_page *);
/* Private metadata adapters for future SDK/UI producers. No I/O or allocation;
 * caller serializes calls, and non-null input must be a complete valid palette
 * outside the source object. They leave the public condition unchanged.
 * store: default/system/web only, count exactly 256. RGB conversion preserves
 * the cache's Index bytes. Does not replace EnableDS initialization.
 * preview: owned snapshot, allocated is 0/1; only allocated 8bpp requires a
 * palette. GET converts it before checking states 4..6; other depths fall back.
 * These snapshots persist across transfer/release/close until explicitly changed.
 * Metadata stores accept states 3..7, except acquisition or unresolved ownership.
 * selector: configurable idle states 4/5/6, accepts the original raw selector;
 * 1002=default, 1004=system, every other value=web. */
uint16_t tw_source_palette8_store(struct tw_source *,unsigned,const struct tw_palette *);
/* Acquire-only conversion-cache publication, before image edits. count1..256,
 * palette outside the source object; preserves Index bytes. Selector1004
 * updates SYSTEM, all others DEFAULT. Unused colors are defined zero instead
 * of reproducing the original short-GetColors uninitialized stack tail.
 * Does not attach page metadata or update preview/web. Condition unchanged. */
uint16_t tw_source_palette8_conversion(struct tw_source *,const struct tw_palette *);
uint16_t tw_source_palette8_preview(struct tw_source *,uint16_t,uint16_t,const struct tw_palette *);
uint16_t tw_source_palette8_selector(struct tw_source *,uint32_t);
/* Register an optional system-color reader on fresh state3, once. Without a
 * reader the non-palette-display behavior applies (zero OS-reserved colors).
 * initialize builds web/fixed/identity tables without bitmap allocation.
 * It retains the original partial GetColors/fixed-tail effect. It accepts any
 * state, except acquisition reentry, and leaves the public condition alone.
 * On reader failure web/default update, system stays unchanged; the private
 * error records the cause. EnableDS continues, like original void initializer.
 * The reader is synchronous, serialized, must not reenter or modify the source,
 * and may write only the supplied snapshot. Colors remain source-owned;
 * backend context must stay valid for the source lifetime. */
int tw_source_enable_palette8_system(struct tw_source *,const struct tw_palette_system_backend *);
uint16_t tw_source_palette8_initialize(struct tw_source *);
#endif
