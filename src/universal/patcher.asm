; Universal-D64 file patcher for the Grand Prix Circuit Krill adapter.
; The adapter's single "jsr KrillLoadCompd" is redirected to MyLoad.
; MyLoad looks the requested name up in the regional metadata and its
; variant table (one byte per metadata row):
;   $00      load the file unchanged
;   $80      load the alternate copy (first filename byte | $80)
;   $01-$7f  load the PAL file, then apply patch chunks starting at that number
; Chunks are raw files "<chunk byte>." that load to the variant buffer.
; The first chunk is looked up by name; the others follow the PAL file
; in the directory and are loaded with Krill's load-next (empty name).
; Chunk byte 0 = overhang count (meaningful in the first chunk only).
; Ops:
;   $00 end   $01 next chunk (the directory entry after the previous load)
;   $02 s d l  ascending move (s,d = first-byte offsets minus 1)
;   $03 s d l  descending move (s,d = last-byte offsets plus 1)
;              l: low byte (0 = 256) then remaining whole pages, at most 127
;   $04 p      set pointer   $05 restore overhang
;   $06-$7f    skip (op-5) bytes
;   $80-$bf    xor the next (op&$3f)+1 bytes into memory
;   $c0-$ff    write the next (op&$3f)+1 bytes
; All offsets are relative to the destination start ($0109/$010a).
; Generated input symbols: FileName Metadata NFILES KrillLoadCompd
; KrillLoadRaw Table Vars PartA PartB PartC PxBuffer
; The four parts are emitted consecutively; the boot copies them into place.
IP   = $e4
PTR  = $e6
SRC  = $e8
DST  = $ea
LEN  = $ec
TMP  = $ee
LoaderOffset = $e2

OvhCount  = Vars+0
ChunkName = Vars+1      ; chunk byte, ".", 0
BufLo     = Vars+4
BufHi     = Vars+5
OvhLo     = Vars+6
OvhHi     = Vars+7
ClearLen  = Vars+8
PartD     = Vars+9

; ---------------------------------------------------------------- part A
PartABlob:
!pseudopc PartA {
MyLoad:
    php
    ldx #0
    ldy #0
Find:
    lda Metadata,x
    cmp FileName
    bne FindNext
    lda Metadata+1,x
    cmp FileName+1
    beq Found
FindNext:
    txa
    clc
    adc #6
    tax
    iny
    bne Find                ; the adapter already found the name
Found:
    lda Table,y
    bpl NotAlt
    lda FileName
    ora #$80
    sta FileName
    bne Plain
NotAlt:
    beq Plain
    sta ChunkName
    lda LoaderOffset
    pha
    lda LoaderOffset+1
    pha
    jsr LoadChunk
    bcc HaveChunk
    tax
    pla
    pla
    plp
    txa
    sec
Ret:
    rts
HaveChunk:
    jsr GetB
    sta OvhCount
    tay
    beq NoOvh
    jsr OvhPtr
SaveOvh:
    dey
    lda ($04),y
    sta (DST),y
    tya
    bne SaveOvh
NoOvh:
    pla
    sta LoaderOffset+1
    pla
    sta LoaderOffset
    plp
    jsr DoLoad
    bcs Ret
    jsr BufPtr
    jsr GetB                ; skip header byte
    jmp Interp
Plain:
    plp
DoLoad:
    ldx #<FileName
    ldy #>FileName
    jmp KrillLoadCompd

LoadChunk:
    ldx #<ChunkName
    ldy #>ChunkName
LoadCommon:
    clc
    jsr KrillLoadRaw
    pha
    jsr BufPtr
    pla
    rts
PartAEnd:
!if PartAEnd > PartA+$84 { !error "patcher part A too large" }
}

; ---------------------------------------------------------------- part B
PartBBlob:
!pseudopc PartB {
Interp:
    jsr GetB
    beq Done
    bmi Run
    cmp #4
    bcc Low
    beq SetPtr
    cmp #5
    beq Restore
    sbc #5                  ; carry is set
    clc
    adc PTR
    sta PTR
    bcc Interp
    inc PTR+1
    bcs Interp
Low:
    lsr
    beq Next
    ror TMP                 ; bit 7 = descending
    jmp Move
Next:                       ; zero-length name: Krill loads the next dir entry
    ldx #<(ChunkName+2)
    ldy #>(ChunkName+2)
    jsr LoadCommon
    bcc +
    rts
+   jsr GetB
    jmp Interp
SetPtr:
    ldx #PTR
    jsr GetW
    jmp Interp
Restore:
    ldy OvhCount
    jsr OvhPtr
-   dey
    lda (DST),y
    sta ($04),y
    tya
    bne -
    beq Interp
Run:
    sta TMP
-   jsr GetB
    bit TMP
    bvs +
    eor (PTR),y
+   sta (PTR),y
    ldx #PTR
    jsr IncX
    dec TMP
    lda TMP
    and #$3f
    cmp #$3f
    bne -
    beq Interp
Done:
    lda #0
    ldy ClearLen
    beq +
-   dey
    sta PxBuffer,y
    bne -
+   clc
    rts
OvhPtr:
    lda OvhLo
    sta DST
    lda OvhHi
    sta DST+1
    rts
BufPtr:
    lda BufLo
    sta IP
    lda BufHi
    sta IP+1
    rts
PartBEnd:
!if PartBEnd > PartB+$a0 { !error "patcher part B too large" }
}

; ---------------------------------------------------------------- part C
PartCBlob:
!pseudopc PartC {
Move:                       ; pre-step copy, 23 cycles per byte
    ldx #SRC
    jsr GetW
    ldx #DST
    jsr GetW
    jsr GetB
    sta LEN
    jsr GetB
    sta LEN+1
    lda #$c8                ; iny
    ldx #$00
    ldy #$e6                ; inc zp
    bit TMP
    bpl +
    lda #$88                ; dey
    ldx #$ff
    ldy #$c6                ; dec zp
+   sta Step
    stx Wrap+1
    sty AdjS
    sty AdjD
    ldx LEN
    ldy #0
Step:
    iny
Wrap:
    cpy #0
    bne +
AdjS:
    inc SRC+1
AdjD:
    inc DST+1
+   lda (SRC),y
    sta (DST),y
    dex
    bne Step
    dec LEN+1
    bpl Step
    jmp Interp
IncX:
    inc 0,x
    bne +
    inc 1,x
+   rts
GetW:                       ; base-relative word into 0,x / 1,x
    jsr GetB
    clc
    adc $0109
    sta 0,x
    jsr GetB
    adc $010a
    sta 1,x
    rts
PartCEnd:
!if PartCEnd > PartC+$70 { !error "patcher part C too large" }
}

; ---------------------------------------------------------------- part D
PartDBlob:
!pseudopc PartD {
GetB:                       ; A = next byte, Y = 0, carry untouched
    ldy #0
    lda (IP),y
    inc IP
    bne +
    inc IP+1
+   ora #0
    rts
PartDEnd:
!if PartDEnd > Vars+$1c { !error "patcher part D too large" }
}
