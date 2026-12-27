; Boot path when KrillInstall fails (SD2IEC and other drives that do not run drive
; code). Placed in the unused bytes of UB after the boot code; the boot's
; "bcs InstallFailure" lands here. With the D81, the KERNAL loader file KM is
; loaded over Krill's resident and the boot carries on as after a good install.
; The D64 has no KM (it is full), so it shows which drives and image to use.
BootDevice   = $09af
AfterInstall = $0935
ShimDevice   = $0506
ShimLoadVec  = $0507
ShimSaveVec  = $0509

* = $09b0
Fail:
    sei
    lda #$37
    sta $01
    lda #2
    ldx #<KmName
    ldy #>KmName
    jsr $ffbd                   ; SETNAM
    lda #1
    ldx BootDevice
    ldy #1
    jsr $ffba                   ; SETLFS
    lda #0
    jsr $ffd5                   ; LOAD "KM" to $0500
    bcs Message
    lda $0500
    cmp #$4c                    ; a file "KM" that is not the loader: show the message
    bne Message
    lda BootDevice
    sta ShimDevice
    lda $0330
    sta ShimLoadVec
    lda $0331
    sta ShimLoadVec+1
    lda $0332
    sta ShimSaveVec
    lda $0333
    sta ShimSaveVec+1
    sei
    jmp AfterInstall
Message:
    jsr $ffcc                   ; CLRCHN
    lda #$37
    sta $01
    lda #$1b
    sta $d011
    ldx #0
-   lda Text,x
    beq +
    jsr $ffd2
    inx
    bne -
+   cli
Halt:
    jmp Halt
KmName:
    !text "KM"
Text:
    !byte $93,$0d
    !text " THIS DISK NEEDS A 1541, 1571 OR 1581",$0d
    !text " DRIVE OR ONE THAT RUNS DRIVE CODE",$0d
    !text " (ULTIMATE, PI1541 AND SIMILAR).",$0d,$0d
    !text " ON SD2IEC AND SIMILAR DEVICES",$0d
    !text " USE THE D81 IMAGE.",$0d,0
FailEnd:
!if FailEnd > $1000 { !error "fallback boot overlaps the installer" }
