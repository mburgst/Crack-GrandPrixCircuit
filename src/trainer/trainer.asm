.encoding "petscii_upper"
// Race trainer for Grand Prix Circuit (PAL and NTSC, one build each).
// Loaded as a raw file to $9dc0 right after the race program GP, and only when
// the trainer menu's master switch is on. $9dba-$9f87 still holds the power-up pattern
// in every capture, so neither the CPU nor the VIC uses it. ($9a00-$9bff looks idle to
// the CPU but holds sprites.)
// All game addresses come from trainer-symbols.inc; tools/build_trainer.py finds
// them by code signature in the regional GP files.
//
// Opts is one resident byte, so key presses in a race also hold for later races.
#import "trainer-symbols.asm"

.const OPT_DAMAGE = $01 // key 4
.const OPT_ENGINE = $02 // key 5
.const OPT_SPIN = $04   // key 6
.const OPT_GEARS = $08  // key 7
.const OPT_TURBO = $10  // key 8
.const OPT_PILOT = $20  // key 9
.label PTR = $e4        // inside the loader zero page the adapter saves
.const FLASH_ON = 5
.const FLASH_OFF = 2
.const FLASH_TIME = 12

* = $9dc0
// Called by the resident loader hook with the loader zero page still saved.
Install:
    ldx #0
!entry:
    lda Hooks,x
    sta PTR
    lda Hooks+1,x
    sta PTR+1
    ldy #0
!byte:
    lda Hooks+2,x
    sta (PTR),y
    inx
    iny
    cpy #4
    bne !byte-
    inx
    inx
    cpx #HooksEnd-Hooks
    bne !entry-
    lda #0
    rts

// address, four new bytes (the last one repeats the original byte or is a NOP)
Hooks:
    .word MainLoop
    .byte $20, <Frame, >Frame, MainLoop3
    .word KeyScan
    .byte $20, <Keys, >Keys, $ea
    .word DamageAdd
    .byte $4c, <Damage, >Damage, DamageAdd3
    .word CrashCall
    .byte $20, <CrashDamage, >CrashDamage, CrashCall3
    .word WallCrash
    .byte $20, <Wall, >Wall, $ea
    .word HeatStore
    .byte $20, <Heat, >Heat, $ea
    .word SpinStart
    .byte $20, <Spin, >Spin, $ea
HooksEnd:

// ------------------------------------------------ once per race loop pass
Frame:
    lda DemoMode
    ora Stop
    bne !run+
    ldx #1
    lda Opts
    and #OPT_PILOT
    beq !pilotOff+
    stx PilotOn
    stx AutoPilot
    stx AutoSteer
    stx AutoSpeed
    bne !gears+
!pilotOff:
    cmp PilotOn
    beq !gears+
    sta PilotOn
    sta AutoPilot
    sta AutoSteer
    sta AutoSpeed
!gears:
    lda Opts
    and #OPT_GEARS|OPT_TURBO|OPT_PILOT
    beq !gearsOff+
    stx GearsOn
    stx AutoGears
    bne !turbo+
!gearsOff:
    cmp GearsOn
    beq !turbo+
    sta GearsOn
    lda LevelGears
    ora AutoPilot           // the original developer key may still drive
    sta AutoGears
!turbo:
    lda Opts
    and #OPT_TURBO
    beq !turboOff+
    stx TurboOn
    lda Turbo
    bne !run+
    stx Turbo
    lda #220
    jsr SetSpeed
    jmp !run+
!turboOff:
    cmp TurboOn
    beq !run+
    sta TurboOn
    sta Turbo
!run:
    jmp RaceStep

// ------------------------------------------------ keys 4-9, every frame IRQ
Keys:
    lda Flash
    beq !scan+
    dec Flash
    bne !scan+
    lda #0
    sta $d020
!scan:
    lda #$e1                // rows 1-4 together
    sta $dc00
    lda $dc01
    and #$09
    cmp #$09
    beq !none+
    lda #$ff                // a joystick in port 2 also pulls rows low
    sta $dc00
    lda $dc00
    ora #$e0
    sta StickRows
    lda $dc01
    sta StickCols
    ldx #5
!next:
    lda KeyRow,x
    sta $dc00
    lda $dc01
    and KeyCol,x
    bne !miss+
    lda StickRows
    cmp #$ff
    beq !hit+
    cmp KeyRow,x
    beq !hit+
    lda StickCols           // low without our row: another row's key
    and KeyCol,x
    bne !hit+
!miss:
    dex
    bpl !next-
    bmi !done+
!hit:
    lda Latch
    bne !done+
    inc Latch
    ldy #FLASH_ON
    lda Opts
    eor KeyBit,x
    sta Opts
    and KeyBit,x
    bne !color+
    ldy #FLASH_OFF
!color:
    sty $d020
    lda #FLASH_TIME
    sta Flash
    bne !done+
!none:
    lda #0
    sta Latch
!done:
    lda #0                  // replaced: lda #0, sta CtrlHeld
    sta CtrlHeld
    rts

KeyRow: .byte $fd, $fb, $fb, $f7, $f7, $ef  // 4 5 6 7 8 9
KeyCol: .byte $08, $01, $08, $01, $08, $01
KeyBit: .byte OPT_DAMAGE, OPT_ENGINE, OPT_SPIN, OPT_GEARS, OPT_TURBO, OPT_PILOT

// ------------------------------------------------ effects
Damage:                     // replaces ldx LevelDamage; beq rts
    ldx LevelDamage
    beq !rts+
CrashDamage:
    lda Opts
    and #OPT_DAMAGE
    bne !rts+
    inc DamageCount
    jmp DamageDraw
!rts:
    rts

Wall:                       // replaces lda #$3c, sta DamageCount
    lda Opts
    and #OPT_DAMAGE
    bne !rts-
    lda #$3c
    sta DamageCount
    rts

Heat:                       // replaces sta EngineHeat, cmp #$78 (carry set = blown)
    sta EngineHeat
    cmp #$78
    bcc !rts-
    lda Opts
    and #OPT_ENGINE
    beq !blown+
    lda #$77
    sta EngineHeat
    clc
    rts
!blown:
    sec
    rts

Spin:                       // replaces lda #8, sta Stop
    lda Opts
    and #OPT_SPIN
    bne !rts-
    lda #8
    sta Stop
    rts

PilotOn: .byte 0
GearsOn: .byte 0
TurboOn: .byte 0
Flash: .byte 0
Latch: .byte 0
StickRows: .byte 0
StickCols: .byte 0
TrainerEnd:
.errorif TrainerEnd > $9f88, "race trainer exceeds $9dc0-$9f87"
