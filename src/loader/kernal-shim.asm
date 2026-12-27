; KERNAL loader for drives that cannot run Krill's drive code (SD2IEC and similar).
; File "KM" on the D81 only. When KrillInstall fails, the boot loads this file over
; Krill's resident ($0500-$0763) and fills in Device, LoadVec and SaveVec. The entry
; points keep Krill's addresses, so the adapter, the universal patcher, the trainer
; hook and the score saver stay unchanged:
;   $0500 loadraw   X/Y -> name (zero terminated, at most 2 bytes); empty name = the
;                   next patch chunk; C set = load to loadaddrlo/hi, C clear = own address
;   $050e loadcompd the same name with bit 7 set in its second byte: the unpacked copy;
;                   C set = load to $0109/$010a (the adapter's destination)
;   $0503 save      X/Y -> Krill save parameters (name, from, length), as "@0:name"
; All return A=0/C clear on success, A<>0/C set on an error, like Krill.
; The callers have already set SEI, $01=$35, paused the CIA timers and released the
; serial lines. Each call saves what the KERNAL touches (zero page $90-$c4, $02a1, the IRQ,
; NMI and STOP vectors at $0314/$0318/$0328, $d01a, $dd02, $01 and the 26 stack bytes
; below the stack pointer, where the patcher and the trainer hook live) and restores it.
; The KERNAL routines are reached through the ILOAD/ISAVE vectors as they were at boot,
; so a JiffyDOS or other replacement KERNAL is used as it is.

loadaddrlo = $e0
NamePtr    = $f0                    ; Krill zero page the patcher does not use; the callers restore it
DestLo     = $f2
DestHi     = $f3
loadaddrhi = $e1
endaddrlo  = $e7
endaddrhi  = $e8
Dest0109   = $0109

* = $0500
LoadRaw:    jmp KLoadRaw            ; $0500
SaveEntry:  jmp KSave               ; $0503
Device:     !byte 8                 ; $0506  filled in by the boot
LoadVec:    !word $f4a5             ; $0507  boot: copy of $0330
SaveVec:    !word $f5ed             ; $0509  boot: copy of $0332
RawLen:     !byte 0                 ; $050b
SA:         !byte 0                 ; $050c
NameLen:    !byte 0                 ; $050d
!if * != $050e { !error "loadcompd entry moved" }
LoadCompd:  jmp KLoadCompd          ; $050e

KLoadCompd:
    php
    stx CopyC+1
    sty CopyC+2
    ldy #0
CopyC:
    lda $ffff,y
    beq +
    sta CompdName,y
    iny
    cpy #2
    bne CopyC
+   sty NameLen
    lda CompdName+1                 ; the copy's name: second byte | $80 (Krill hashes
    ora #$80                        ; two name bytes, so it must differ there)
    sta CompdName+1
    ldx #<CompdName
    ldy #>CompdName
    plp
    lda #1                          ; own address
    bcc DoLoad
    lda Dest0109
    sta DestLo
    lda Dest0109+1
    sta DestHi
    lda #0
    beq DoLoad

KLoadRaw:
    php
    stx CopyR+1
    sty CopyR+2
    ldy #0
CopyR:
    lda $ffff,y
    beq +
    sta RawName,y
    iny
    cpy #2
    bne CopyR
+   cpy #0
    bne +
    inc RawName                     ; load-next: the chunks of a chain are "<n>.", "<n+1>." ...
    ldy RawLen
+   sty RawLen
    sty NameLen
    ldx #<RawName
    ldy #>RawName
    plp
    lda #1
    bcc DoLoad
    lda loadaddrlo
    sta DestLo
    lda loadaddrhi
    sta DestHi
    lda #0

; A = secondary address (0 = to DestLo/Hi), X/Y = name, NameLen = its length
DoLoad:
    sta SA
    stx NamePtr
    sty NamePtr+1
    jsr Enter
    lda DestLo
    sta $c3
    lda DestHi
    sta $c4
    lda #0
    jsr CallLoad
    stx endaddrlo                   ; Leave restores $90-$c4 only
    sty endaddrhi
    jmp Finish

KSave:                              ; DestLo/Hi point at the parameters (a save loads nothing)
    stx DestLo
    sty DestHi
    ldy #0
    lda (DestLo),y
    sta CopyS+1
    iny
    lda (DestLo),y
    sta CopyS+2
    ldy #0
CopyS:
    lda $ffff,y
    beq +
    sta SaveName+3,y
    iny
    cpy #2
    bne CopyS
+   iny
    iny
    iny
    sty NameLen
    lda #1
    sta SA
    lda #<SaveName
    sta NamePtr
    lda #>SaveName
    sta NamePtr+1
    jsr Enter
    ldy #2
    lda (DestLo),y                  ; from
    sta $c1
    ldy #4
    clc
    adc (DestLo),y                  ; + length = end
    sta $ae
    ldy #3
    lda (DestLo),y
    sta $c2
    ldy #5
    adc (DestLo),y
    sta $af
    jsr CallSave
Finish:
    lda #$ff
    bcs +
    lda $90
    and #$83                        ; time-outs, device not present
+   sta Status
    jsr Leave
    lda Status
    bne Failed
    clc
    rts
Failed:
    sec
    rts

CallLoad:
    jmp (LoadVec)
CallSave:
    jmp (SaveVec)

; Save what the KERNAL may change and set up its environment, with the
; name, secondary address and device in its zero page.
Enter:
    tsx
    stx SpillSP
    ldy #25
-   lda $0100,x
    sta Spill,y
    dex
    dey
    bpl -
    ldx #$34
-   lda $90,x
    sta ZpSave,x
    dex
    bpl -
    ldx #5
-   ldy VecAddr,x
    lda $0300,y
    sta VecSave,x
    lda VecStub,x
    sta $0300,y
    dex
    bpl -
    lda $d01a
    sta SavedD01a
    lda #0
    sta $d01a                       ; a latched raster flag fires after the load, as with Krill
    lda $02a1                       ; RS232 flags: the KERNAL's TALK/LISTEN waits while bits 0-1 are set
    sta Saved2a1
    lda $dd02
    sta SavedDd02
    lda #0
    sta $02a1
    lda #$3f
    sta $dd02
    lda $01
    sta SavedPort
    lda #$36                        ; KERNAL and I/O, RAM at $a000-$bfff
    sta $01
    lda #0
    sta $9d                         ; no "SEARCHING" / "LOADING" messages
    sta $90
    sta $ad                         ; StopStub: no save pointer in page 2 during a load
    lda NameLen
    sta $b7
    lda NamePtr
    sta $bb
    lda NamePtr+1
    sta $bc
    lda SA
    sta $b9
    lda Device
    sta $ba
    rts

Leave:
    sei
    lda SavedPort
    sta $01
    lda SavedDd02
    sta $dd02
    lda Saved2a1
    sta $02a1
    ldx #5
-   ldy VecAddr,x
    lda VecSave,x
    sta $0300,y
    dex
    bpl -
    ldx #$34
-   lda ZpSave,x
    sta $90,x
    dex
    bpl -
    lda SavedD01a
    sta $d01a
    ldx SpillSP
    ldy #25
-   lda Spill,y
    sta $0100,x
    dex
    dey
    bpl -
    rts

IrqStub:                            ; a CIA 1 flag can be pending (the timers are paused):
    tsx                             ; return with I set, so it does not fire again and again,
    lda $0104,x                     ; and leave the flag for the game after the call
    ora #$04
    sta $0104,x
    jmp $ea81                       ; KERNAL: restore registers, RTI
NmiStub:                            ; the KERNAL's NMI code would change $02a1 (RS232) and hang the save
    rti
; The KERNAL calls STOP once per byte of a LOAD or SAVE. The game keeps data at $02a1
; (the score sector buffer is $0200-$02ff), and the KERNAL's LISTEN/TALK/UNTALK hang
; while $02a1 bits 0-1 are set (RS232 busy). So $02a1 stays 0 during the call and its
; real value lives in Saved2a1: a byte loaded there moves to Saved2a1, and a save puts
; it back only while that byte is sent. Leave writes Saved2a1 back.
StopStub:
    lda $02a1
    beq +
    sta Saved2a1                    ; just loaded, or just sent
+   lda $ad
    cmp #$02
    bne Zero
    lda $ac
    cmp #$a0                        ; a save has sent $02a0: $02a1 is next
    bne Zero
    lda Saved2a1
    !byte $2c                       ; bit abs: skip the lda #0
Zero:
    lda #0
    sta $02a1
    lda #1                          ; Z clear: STOP not pressed
    rts

VecAddr:    !byte $14,$15,$18,$19,$28,$29
VecStub:    !byte <IrqStub,>IrqStub,<NmiStub,>NmiStub,<StopStub,>StopStub
CompdName:  !byte 0,0
RawName:    !byte 0,0
SaveName:   !text "@0:"
            !byte 0,0
Status:     !byte 0
SavedD01a:  !byte 0
SavedDd02:  !byte 0
Saved2a1:   !byte 0
SavedPort:  !byte 0
SpillSP:    !byte 0
VecSave:    !fill 6,0
ZpSave:     !fill $35,0
Spill:      !fill 26,0
ShimEnd:
!if ShimEnd > $0764 { !error "KERNAL shim overlaps the patcher variables at $0764" }
