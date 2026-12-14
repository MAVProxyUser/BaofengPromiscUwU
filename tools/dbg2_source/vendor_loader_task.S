/* Replacement task entry in free loader RAM, after its original initialization. */
.text
.global loader_task
loader_task:
    lrw r3,0x03001600
    jsr r3
    lrw r3,0x12190
    jsr r3
    lrw r3,0x120e8
    jsr r3
    movi r0,100
    lrw r3,0x1239c
    jsr r3
    movi r0,32
    lrw r3,0x11cf4
    jsr r3
    lrw r3,0x12614
    jsr r3
1:  br 1b
.align 2
