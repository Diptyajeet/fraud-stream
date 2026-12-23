# Data summary

Simulated data (Kaggle kartik2112/fraud-detection). Months use unix_time, so they read 2012-2013.

```text

## fraudTrain.csv: 1,296,675 rows, 0 duplicates
                         dtype  missing   unique
Unnamed: 0               int64        0  1296675
trans_date_trans_time      str        0  1274791
cc_num                   int64        0      983
merchant                   str        0      693
category                   str        0       14
amt                    float64        0    52928
first                      str        0      352
last                       str        0      481
gender                     str        0        2
street                     str        0      983
city                       str        0      894
state                      str        0       51
zip                      int64        0      970
lat                    float64        0      968
long                   float64        0      969
city_pop                 int64        0      879
job                        str        0      494
dob                        str        0      968
trans_num                  str        0  1296675
unix_time                int64        0  1274823
merch_lat              float64        0  1247805
merch_long             float64        0  1275745
is_fraud                 int64        0        2

Time range: 2012-01-01 00:00:18 to 2013-06-21 12:13:37
Fraud rate: 0.5789%
             rows  fraud  fraud_rate
unix_time                           
2012-01     52525    506    0.009634
2012-02     49866    517    0.010368
2012-03     70939    494    0.006964
2012-04     68078    376    0.005523
2012-05     72532    408    0.005625
2012-06     86064    354    0.004113
2012-07     86596    331    0.003822
2012-08     87359    382    0.004373
2012-09     70652    418    0.005916
2012-10     68758    454    0.006603
2012-11     70421    388    0.005510
2012-12    141060    592    0.004197
2013-01     52202    343    0.006571
2013-02     47791    336    0.007031
2013-03     72850    444    0.006095
2013-04     66892    302    0.004515
2013-05     74343    527    0.007089
2013-06     57747    334    0.005784

## fraudTest.csv: 555,719 rows, 0 duplicates
                         dtype  missing  unique
Unnamed: 0               int64        0  555719
trans_date_trans_time      str        0  544760
cc_num                   int64        0     924
merchant                   str        0     693
category                   str        0      14
amt                    float64        0   37256
first                      str        0     341
last                       str        0     471
gender                     str        0       2
street                     str        0     924
city                       str        0     849
state                      str        0      50
zip                      int64        0     912
lat                    float64        0     910
long                   float64        0     910
city_pop                 int64        0     835
job                        str        0     478
dob                        str        0     910
trans_num                  str        0  555719
unix_time                int64        0  544760
merch_lat              float64        0  546490
merch_long             float64        0  551770
is_fraud                 int64        0       2

Time range: 2013-06-21 12:14:25 to 2013-12-31 23:59:34
Fraud rate: 0.3860%
             rows  fraud  fraud_rate
unix_time                           
2013-06     30058    133    0.004425
2013-07     85848    321    0.003739
2013-08     88759    415    0.004676
2013-09     69533    340    0.004890
2013-10     69348    384    0.005537
2013-11     72635    294    0.004048
2013-12    139538    258    0.001849
```
