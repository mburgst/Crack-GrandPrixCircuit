.encoding "petscii_upper"
// BOOT of the universal D64 with the shared TrainerMenuKit menu.
// The menu runs once from the BOOT file itself. The part at $c000 survives the
// KERNAL load of UB, which reads BootstrapName (variant) and TrainerOpts.
// Key D shows the game instructions (guide.txt) and returns to the menu.
// Key C clears the best lap tables on disk after a Y confirmation (reset-records.asm).
// The build packs this program with Dali; it unpacks itself to $0801 again.
#import "trainer-menu-symbols.asm"
#import "kit-labels.asm"
#import "guide-config.asm"
.const GUIDE_SCREEN = $0400     // same screen and colours as the menu
.const GUIDE_COLOR_TITLE = 1
.const GUIDE_COLOR_LINE = 6
.const GUIDE_COLOR_HEAD = 14
.const GUIDE_COLOR_TEXT = 15
* = $0801
.byte $0b, $08, $0a, $00, $9e
.text "2304"
.byte 0, 0, 0
* = $0900
    ldx #0
CopyResident:
    lda ResidentSource,x
    sta $c000,x
    inx
    bne CopyResident
    lda $02a6
    bne ShowMenu
    lda #2                  // NTSC computer: the row shows NTSC and is read-only
    sta KitGated+MUSIC_ITEM
    lda #1
    sta KitDefault+MUSIC_ITEM
ShowMenu:
    jsr TM_COLD
MenuDone:
    cmp #TM_RET_DOCS
    bne NotDocs
    jsr guide_show
    jmp Resume
NotDocs:
    cmp #TM_RET_RECORDS
    bne Start
    jsr reset_records
Resume:
    jsr TM_RESUME
    jmp MenuDone
Start:
    jmp $c000

.fill $0a00-*, $ea         // fill to the next page
ResidentSource:
.pseudopc $c000 {
    jmp Selected
TrainerOpts: .byte 0        // $c003: bit 7 = trainers on, bits 0-5 = keys 4-9
MusicChoice: .byte 0        // $c004: 0 PAL, 1 NTSC speed
Selected:
    lda $ba
    cmp #8
    bcs HaveDevice
    lda #8
HaveDevice:
    sta ActiveDevice
    lda $02a6
    beq SetName             // "NB"
    lda #$50
    sta BootstrapName
    ldx MusicChoice
    beq SetName
    lda #$58                // "PX"
    sta BootstrapName+1
SetName:
    ldx #0
    stx $c6
PrintLoading:
    lda LoadingText,x
    beq LoadBootstrap
    jsr $ffd2
    inx
    bne PrintLoading
LoadBootstrap:
    lda #2
    ldx #<UbName
    ldy #>UbName
    jsr $ffbd
    lda #1
    ldx ActiveDevice
    ldy #1
    jsr $ffba
    lda #0
    jsr $ffd5
    bcs LoadError
    jmp $0900
LoadError:
    ldx #0
RetryPrint:
    lda RetryText,x
    beq RetryWait
    jsr $ffd2
    inx
    bne RetryPrint
RetryWait:
    jsr $ffe4
    cmp #$0d
    bne RetryWait
    jmp LoadBootstrap       // region, speed, trainers and device are kept
ActiveDevice: .byte 8
BootstrapName: .text "NB"
UbName: .text "UB"
RetryText: .byte 13
               .text "?LOAD ERROR - RETURN TO RETRY"
               .byte 13, 0
LoadingText: .byte $93, $05, 13
               .text "LOADING GRAND PRIX CIRCUIT"
               .byte 0
ResidentEnd:
.errorif ResidentEnd > $c100, "resident menu part exceeds one page"
}
.errorif * > TM_BASE, "boot code overlaps the menu"
.fill TM_BASE-*, 0
.import binary "trainer-menu.bin"
#import "guide-reader.asm"
#import "guide-tables.asm"
#import "guide-text1.asm"
#import "guide-text2.asm"
#import "reset-records.asm"
