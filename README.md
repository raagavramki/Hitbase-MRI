# AI Cancer Detection Pipeline 
https://universe.roboflow.com/search?q=class%3Aglioma

A Glioma Segmentation and Tumor Grade Classification Pipeline 
The Pipeline is 2 fold:
1. The Vision Element - Detecting Gliomas using the encoder-decoder transformer architecture. 
2. The Multimodal Element - Including Patient History (what a good doc does?) and write the final report

A 3rd part can be built to supplement this - an RL based loop. Tokenize radiologist feedback at both ends, to improve the glioma detection and to improve the report generation, to better analyze the symptoms and how they correlate. Penalize false positive and true negatives (rare diseases?) since cancer is actually pretty rare, dont wanna give positive a lot, or fuck up a negative diagnosis. 
 
## The Vision Element: 

Combine a Swin Encoder and Gated Attention U-Net. Refer to BraTS Winners, get in touch with them and ask them for collab. To build an end-to-end solution. If they're busy just take advicce from them wherever possible. 
I used attention rollout to mark the glioma regions in the brain. GradCam++. 
it's a segmentation problem? 
One NN Loop to ___
The other to 'create' the GT. 

What happens once I identify artifacts? 
binary/triary classifer: cancer positive or negative. (inconclusive?) Is keeping this extra class going to decrease accuracy or am I just giv
ing the model an excuse to fuck up? Or alternatively, more resources go into minimizing this inconclusive result. 

## The Multimodal Element:

1. Understand how you make multi-modal medical transformers in the first place. 
2. How is patient data embedded and stuff? Better privacy. 
3. This requires a fine-tuned medical transformer. A vector database that has all medical information. And a database with patient records, look at how they present during the initial admit and how they behave over time. "teach" it how these symptoms progress and how to do a diagnosistic sweep. To cut down options over time. (Logical diagnosis, idr the word for this)

### Extra Steps: Quantum Models and the hardware for the same(?)


https://www.synapse.org/Synapse:syn53708249/wiki/627759
https://bccl-iiith.github.io/Workshop_Neuroimaging/outline
https://github.com/BCCL-IIITH/Workshop_Neuroimaging
https://radiologykey.com/a-walk-through-the-spatial-frequency-domain/
https://tumourclassification.iarc.who.int/welcome/
https://docs.monai.io/en/stable/networks.html
https://github.com/AGnias47/brats-challenge-cis-5528/tree/main
https://github.com/orthanc-server/orthanc-setup-samples/tree/master/docker/dicom-association
https://github.com/tomaroberts/nii2dcm
https://slicer.readthedocs.io/en/latest/
https://github.com/Slicer/Slicer

- Epoch 74: Dice: 0.777493953704834+ HD95: 3.4005855917930603 (Best Model so far)

vs. 

- Epoch 75: Dice: 0.7769311666488647+ HD95: 2.7992707192897797
https://orthanc-PROJECT_NUMBER.us-central1.run.app

ohif link
Service URL: https://ohif-PROJECT_NUMBER.us-central1.run.app

api link
https://brats-api-PROJECT_NUMBER.us-central1.run.app