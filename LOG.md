# George: LOG BOOK

## 15 Dec 2026, 10:10pm

It's offical. Goodbye DM-01. Hello George.

## 15 Dec 2026, 9:31pm

PCB design is practically ready to get the first 5x units manufactured. I also just threw out a tonne of test prints for the casing which makes me realise that prototyping with a 3D printer leads to lots of waste. I wish I could smelt down my prints, create new material, and feed it back into the printer. 

This reminds me of a PDF I read titled [How to Make Almost Anything]([How to Make Almost Anything](https://cba.mit.edu/docs/papers/12.09.FA.pdf) by Neil Gershenfeld who spoke about the future of fabrication where makers could reassemble components like lego pieces, before we eventually get to molecular level rearrangement in the near future. 

Will save that thread for another day however. 

## 15 Dec 2026, 11:17am

I was just getting a quote for some gear for a seperate project and was met with a list products with codes as names. This experience was really hard for me to differentiate what I was even looking at. Which made me realise DM-01 is a bad name for understanding what the product is. Codes like DM-01 are great for SKU numbers but terrible for human readability. 

This is why I'm going to officially change the name of this camera to George. 

The name is inspired by George St here in Sydney. 

This is the place where I've spent hours training my eye to see as a street shooter.

It's also a homage to the city where the camera was born.

I'm unsure if I should attach a number or code after the name. I'm thinking something like George ST-1 looks great. However, it might still be falling into the same category as the DM-01. 

The difference I believe though is the anchoring of _George_ at the beginning of the name. This gives the camera a personality and transforms it from a SKU into a piece of tangible hardware. 

This is an important component of rooting the product into physical reality. 

Even though this means I will have to update the OSHWA naming and description it will be well worth the hassle of sending a short email requesting to update the page. 


## 14 Dec 2026, 1:06pm

Here is the data collection I'm planning on doing during my captures moving forward.

### Essential:

- Shutter, aperture, iso [in camera]
- What is the subject of the image? [manual]
- Why I did I want to capture the moment? [manual]

### New data fields from added sensors:

- What time was the image taken? [in camera]
- How far is the subject from the lens? [in camera]
- What is the brightness of the scene? (measured in lux) [in camera]

### Bonus if possible

- GPS location of images [in camera?]
- What was the weather at the location of the image (how does this impact light?) [Open weather API?]

I also need to decide if it's worth labeling non selected images. I have significantly more throwaways than keeps so it would take up a lot of time labeling images I don't like. However, I think having the inverse of why I didn't choose an image is actually quite insightful.

I also want to note that manually labeling all these images is a time intensive process which needs to be as simple as possible for me to complete. 

## 14 Dec 2026, 9:49am

Working on a PCB design to simplify wiring into one board and reworking the shell. I'd also like to use soft TPU for the shutter buttons. Also, want to note that I'm taking design inspo from my old, matte black Nintendo DSi. 

## 12 Dec 2026, 8:25am

The DM-01 is now OSHW certified. I also think I will just keep the DM-01 name for the time being. Especially because it's already in a few databases under that name. Also, I just got gifted the same Ricoh GR Digital II (2007) that broke and ended up inspiring building the DM-01. It's good I got that camera back because I can use it as a benchmark for the black & white recipe I'm developing for this. I will have to take both cameras into the street, compare the JPEGs and adjust accordingly.

## 11 Dec 2026, 7:24pm

I have put the old HQ lens and sensor back on and added a much larger screen so I can focus the manual lens. The only issue now is hat it's lost how compact it was. I may very well choose to go back to the CM3 lens and the "screenless" setup for ultimate portability. However, I do like the idea of having the camera mount there so I can experiment with different lenses, plus the image quality is closer to I want on this other sensor. 

A few trade off's I am considering but I will continue to test and work through it. Also, in the state the camera currently is with the new massive 2.8 inch screen it is unusable on the street. Currently working on a full casing so I can protect the electronics and secure the body in the shell much more securely.

## 8 Dec 2026, 12:08pm

Just got back from shooting in the city. I really like the setup with the remote shutter. I'm going to continue shooting like this as I develop the camera. However I have also realised the camera performs best in the shadows and darker environments. If I shoot in direct sunlight the images get way too blown out. I will likely adjust the ISO to make sure it's not always overexposed. Other than that the images I did take in the darker spots of the city came out really nice. 

## 8 Dec 2026, 12:08pm

I have realised I need to build a webpage for the DM-01.

Also, I may potentially need to change the name of the camera from DM-01 to something with more personality so it feels like a real product.

I think this will help position the camera as a memorable open-source street alternative to expensive products like the Ricoh GR IV and the FujiFilm X100VI.

Some inspirations for the site and name change include:

-[Tomu](https://tomu.im/)

-[Tangara](https://www.crowdsupply.com/cool-tech-zone/tangara)

-[Baochip](https://www.baochip.com/)

The reason why I like the above include:

1. I like how minimal the Tomu website is and the styling of the monospaced text. Along with this I like the characterisation and naming of the product. This adds personality. The art style reminds me of characters from early 2000s mini clip games. 

2. The Tangara crowd supply page is great because the product looks beautiful. It's presented in the right lighting. There's multiple angles. A demo video. A clear, simple, presentation of what the product is with slick documentation draws me in and makes me want one. 

3. Similar to the Tomu. I also like the styling of Bunnie's Baochip. It also uses the monospace font, and the faded black background. Something else I thought was smart about the Baochip site was that it was created for both humans and AI's. Hence why the site is so minimal. The logo is also beautiful and it makes me want to develop one for the camera. 

## 7 Dec 2026, 3:28pm

I found a solution to my shutter button problem I was having and it's come in the form of a bluetooth shutter remote. I think this is a great option because I can shoot with the remote in my pocket while either dangling the camera off my neck, or simply holding and pointing it in the direction of where I want to take the image. 

I have also finally hidden the ribbon connecting camera to the Pi. It looks much better now. 

Currently I'm building a wider case with better grip and the ability to add a camera strap so I can leave it around my neck.

Also, for the time being I'm using some GoPro lights mounted on the top of the body as my light source if ever I need it.

Excited to continue to build out this camera. It's getting really fun.

And finally. Massive shoutout to Bunnie Huang who's been a big inspiration during the process of creating an open piece of hardware.

## 5 Dec 2026, 3:28pm

I have migrated to the CM3 lens on this new V2 version of the camera. It's much slimmer now which is great. However, the ribbon and the way it connects to the camera is quite awkward. I will need to figure out how to solve this. Also, the only other issue with the CM3 is that there's no lens cap. Makes me worried it might get scratched if I leave in my pocket.

## 3 Dec 2026, 3:45pm

Ok. I have a direction with where I want to take the V2 of the camera. Here's my list.

### ON CAMERA

- NO SCREEN
- TWO BUTTONS (POWER + SHUTTER)
- NO SOUND (DISCREET) - VIBRATION ONLY
- USB-C CHARGING
- DURABLE
- CAN BE THROWN IN A BAG
- POCKETABLE
- REPAIREABLE
- CUSTOMISEABLE (OPEN FIRMWARE)

### OFF CAMERA

- IMAGES DEVELOP AT HOME. COMPUTER OR PHONE WORKS.
- TRAIN YOUR AUTO FOCUS SYSTEM TO FOCUS ON WHAT YOU LIKE.
- CREATE DEVELOPING FORMULAS FOR YOUR IMAGES.

The above will guide the development process from here.

## 3 Dec 2026, 3:10pm

Somehow the camera screen has gotten even more damaged. The whole thing is now completely glitched out. However, I realised something. Maybe I don't even need a screen. Especially if the next lens I swap into the Pi has an autofocus system I'm going to train. The photos from the camera are supposed to be viewed at home. Not in the street. In the street the priority is shooting quickly and on the move. If You're taking time to frame up the shot it's likely you will lose the moment.

I'd also like the camera to have as little buttons and controls as possible. All you should need to do is turn it on, instinctively aim the camera, push the shutter button, then when you're done shooting you plug it into your computer to begin the developing process. Where your photos from the day will slowly appear one by one.

This is similar to how I'd shoot on my first GoPro which also had no screen. I'd take it into the ocean, point it into a barrel and hope for the best. In the beginning I missed most of the shots but not long after that did my intuition on where to stick the camera started to improve. It makes sense this is the same instinct I want to carry into the street because surf photography is also such a fast paced environment where you don't have time to frame up or even check your images. That's the reward for when you get home. 

## 2 Dec 2026, 9:46pm

Left the camera in my bag and have been met with a cracked display. This is unacceptable for a pocket camera. I should be able to throw it in my bag with no protection and it'll be alright.

## 2 Dec 2026, 4:00pm

New lens and components have arrived for the V2. Going to reprogram and assemble tomorrow. 

## 1 Dec 2026, 9:18pm

New colour profile is much better. However, in very strong light the whites get way too blown out. Basically impossible to use in direct sunlight. Works best in and around shadows. Interested to see how the Pi Module 3 sensor and lens performs compared to this.

## 1 Dec 2026, 2:27pm

I want to be able to take this camera everywhere, however, the lens is too big that it can't fit in my pocket. I also worry about exposed electronics breaking if I throw it in a bag. This needs to improve if I want to make it easier to shoot more. 

## 30 Nov 2026, 7:09pm

The recipe for the camera needs to change. It's too harsh. To solve this I will gather all the histograms from my favourite images, find the median among all the data and use that as a base to build the next tone recipe from.

## 29 Nov 2026, 7:26pm

Ergonomics is kinda off. I'd like to aim to get full casing on v3.

## 29 Nov 2026, 7:06pm

Developing images right after taking them slows down shooting in the wild. The solution to this is developing at home when the camera is on the charge.

## 29 Nov 2026, 5:06pm

A lot of the images I take on the bike to work end up super boring as I end up capturing my legs or the ground most of the time.

## 29 Nov 2026, 4:06pm

It's hard shooting without a dedicated button. Sometimes playing around with the tiny built in toggle on the components take so long that you lose the shot.

