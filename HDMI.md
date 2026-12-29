# Get EDID over i2c
You can retrieve the EDID (Extended Display Identification Data) from an HDMI display using the I2C interface. The EDID contains information about the display's capabilities, such as supported resolutions and refresh rates.

## Steps to Retrieve EDID

Edit config.txt to enable I2C:
``` 
dtparam=i2c_arm=on
dtparam=i2c2_iknowwhatimdoing
```

## I2CDetect

```
i2cdetect -y 2 

     0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f
00:                         -- -- -- -- -- -- -- -- 
10: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- 
20: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- 
30: -- -- -- -- -- -- -- -- -- -- 3a -- -- -- -- -- 
40: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- 
50: 50 -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- 
60: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- 
70: -- -- -- -- -- -- -- --                     
```

## Reading the EDID

```
get-edid -b 2 -q | parse-edid
```

```
2
Checksum Correct

Section "Monitor"
        Identifier "LS060R1SX01  bin"
        ModelName "LS060R1SX01  bin"
        VendorName "LZT"
        # Monitor Manufactured week 12 of 2017
        # EDID version 1.3
        # Digital Display
        # Display Physical Size not given. Normal for projectors.
        Gamma 2.20
        Option "DPMS" "false"
        Horizsync 15-240
        VertRefresh 23-75
        # Maximum pixel clock is 300MHz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz
        #Not giving standard mode: 248x155, 60Hz

        #Extension block found. Parsing...
        Modeline        "Mode 8" -hsync -vsync 
        Modeline        "Mode 0" -hsync -vsync 
        Modeline        "Mode 1" 
        Modeline        "Mode 2" 
        Modeline        "Mode 3" 
        Modeline        "Mode 4" 
        Modeline        "Mode 5" 
        Modeline        "Mode 6" 
        Modeline        "Mode 7" 
        Modeline        "Mode 9" -hsync -vsync 
        Modeline        "Mode 10" -hsync -vsync 
        Modeline        "Mode 11" -hsync -vsync 
        Option "PreferredMode" "Mode 8"
EndSection
```