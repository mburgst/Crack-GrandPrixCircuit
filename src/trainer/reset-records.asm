// Menu action "CLEAR BEST LAP TIMES" (KickAssembler, part of the BOOT menu).
// The game keeps one best-lap table per track for practice and for races in the
// score files H0-HG (sectors 0-16; HH is the championship save and stays). A table
// starts with "HIGH"; any other content makes the game set up an empty table.
// After a Y confirmation every table file of this computer's game version (PAL
// names "Hx", NTSC names with a shifted H) that holds a table is replaced by an
// empty one: scratch, then write the original blank content (load address $0200).
// KERNAL I/O on the boot device; $01, VIC and CIA registers are restored and the
// display is left blanked, as the kit expects before TM_RESUME.

.const RR_SCREEN = $0400
.const RR_COLOR = $d800
.const RR_REGS = List().add($d011,$d015,$d016,$d018,$d020,$d021,$dc02,$dc03,$dd00,$dd02)
.const RR_TABLES = 17

reset_records:
    php
    sei
    cld
    lda $01
    pha
    lda #$37
    sta $01
.for (var i = 0; i < RR_REGS.size(); i++) {
    lda RR_REGS.get(i)
    pha
}
    lda #0
    sta $d015
    sta $d020
    sta $d021
    sta $dc03
    lda #$ff
    sta $dc02
    lda $dd02
    ora #3
    sta $dd02
    lda $dd00
    ora #3
    sta $dd00
    lda #$15
    sta $d018
    lda #$08
    sta $d016
    ldx #0
!:  lda #$20
    sta RR_SCREEN,x
    sta RR_SCREEN+$100,x
    sta RR_SCREEN+$200,x
    sta RR_SCREEN+$2e8,x
    lda #1
    sta RR_COLOR,x
    sta RR_COLOR+$100,x
    sta RR_COLOR+$200,x
    sta RR_COLOR+$2e8,x
    inx
    bne !-
    ldx #rr_ask_end-rr_ask-1
!:  lda rr_ask,x
    sta RR_SCREEN+9*40+7,x
    dex
    bpl !-
    ldx #rr_keys_end-rr_keys-1
!:  lda rr_keys,x
    sta RR_SCREEN+12*40+7,x
    lda #15
    sta RR_COLOR+12*40+7,x
    dex
    bpl !-
    lda #$1b
    sta $d011
    jsr rr_release
!:  jsr rr_any_key
    beq !-
    lda #$f7                    // Y: row 3, column 1
    sta $dc00
    lda $dc01
    and #$02
    beq rr_confirmed
    jmp rr_done

rr_confirmed:
    ldx #rr_busy_end-rr_busy-1
!:  lda rr_busy,x
    sta RR_SCREEN+15*40+7,x
    lda #7
    sta RR_COLOR+15*40+7,x
    dex
    bpl !-
    lda $ba
    cmp #8
    bcs !+
    lda #8
!:  sta rr_device
    lda #$c8                    // NTSC: shifted H
    ldx $02a6
    beq !+
    lda #$48                    // PAL
!:  sta rr_name
    lda #0
    sta rr_index
    sta rr_cleared
rr_next:
    ldx rr_index
    lda rr_chars,x
    sta rr_name+1
    lda #$80                    // no file until four bytes were read
    sta rr_status
    // look at the file: load address, then "HI" for a table
    lda #2
    ldx #<rr_name
    ldy #>rr_name
    jsr $ffbd                   // SETNAM
    lda #2
    ldx rr_device
    ldy #2
    jsr $ffba                   // SETLFS
    jsr $ffc0                   // OPEN
    bcs rr_closed
    ldx #2
    jsr $ffc6                   // CHKIN
    bcs rr_closed
    ldy #0
!:  jsr $ffcf                   // CHRIN
    sta rr_head,y
    iny
    cpy #4
    bne !-
    lda $90
    sta rr_status
rr_closed:
    jsr $ffcc                   // CLRCHN
    lda #2
    jsr $ffc3                   // CLOSE
    lda rr_status
    and #$83                    // timeout or device missing: no such file
    bne rr_skip
    lda rr_head+2
    cmp #$48                    // "H"
    bne rr_skip
    lda rr_head+3
    cmp #$49                    // "I"
    bne rr_skip
    // scratch the file
    lda #5
    ldx #<rr_scratch
    ldy #>rr_scratch
    jsr $ffbd
    lda #15
    ldx rr_device
    ldy #15
    jsr $ffba
    jsr $ffc0
    lda #15
    jsr $ffc3
    // write the empty table again: $00 $02, then $00 and 255 times $01
    lda #6
    ldx #<rr_name
    ldy #>rr_name
    jsr $ffbd
    lda #2
    ldx rr_device
    ldy #2
    jsr $ffba
    jsr $ffc0
    bcs rr_error
    ldx #2
    jsr $ffc9                   // CHKOUT
    bcs rr_error
    lda #$00
    jsr $ffd2
    lda #$02
    jsr $ffd2
    lda #$00
    jsr $ffd2
    ldy #255
!:  lda #$01
    jsr $ffd2
    dey
    bne !-
    lda $90
    bne rr_error
    jsr $ffcc
    lda #2
    jsr $ffc3
    inc rr_cleared
rr_skip:
    inc rr_index
    lda rr_index
    cmp #RR_TABLES
    beq !+
    jmp rr_next
!:  ldx #rr_ready_end-rr_ready-1
!:  lda rr_ready,x
    sta RR_SCREEN+15*40+7,x
    lda #5
    sta RR_COLOR+15*40+7,x
    dex
    bpl !-
    jmp rr_wait_end

rr_error:
    jsr $ffcc
    lda #2
    jsr $ffc3
    ldx #rr_fail_end-rr_fail-1
!:  lda rr_fail,x
    sta RR_SCREEN+15*40+7,x
    lda #2
    sta RR_COLOR+15*40+7,x
    dex
    bpl !-
rr_wait_end:
    ldx #rr_cont_end-rr_cont-1
!:  lda rr_cont,x
    sta RR_SCREEN+18*40+7,x
    lda #15
    sta RR_COLOR+18*40+7,x
    dex
    bpl !-
    sei                         // the KERNAL calls may have left IRQs on
    jsr rr_release
!:  jsr rr_any_key
    beq !-
    jsr rr_release
rr_done:
    lda #$0b
    sta $d011
.for (var i = RR_REGS.size()-1; i >= 0; i--) {
    pla
    sta RR_REGS.get(i)
}
    lda #$7f                    // no key row selected for the menu's next scan
    sta $dc00
    pla
    sta $01
    plp
    rts

rr_release:                     // until no key has been down for a while
    ldy #0
!:  jsr rr_any_key
    bne rr_release
    dey
    bne !-
    rts

rr_any_key:                     // Z clear when any key is down
    lda #0
    sta $dc00
    lda $dc01
    eor #$ff
    rts

.encoding "screencode_upper"
rr_ask:   .text "CLEAR ALL BEST LAP TIMES?"
rr_ask_end:
rr_keys:  .text "Y = YES, OTHER KEY = NO"
rr_keys_end:
rr_busy:  .text "CLEARING, PLEASE WAIT..."
rr_busy_end:
rr_ready: .text "BEST LAP TIMES CLEARED. "
rr_ready_end:
rr_fail:  .text "DISK ERROR, NOT CLEARED."
rr_fail_end:
rr_cont:  .text "PRESS A KEY"
rr_cont_end:
.encoding "petscii_upper"
rr_chars:   .text "0123456789ABCDEFG"
rr_scratch: .text "S0:"
rr_name:    .text "H0,P,W"
rr_device:  .byte 8
rr_index:   .byte 0
rr_cleared: .byte 0
rr_status:  .byte 0
rr_head:    .fill 4, 0
.errorif * > $a000, "reset code must not lie under the BASIC ROM"
