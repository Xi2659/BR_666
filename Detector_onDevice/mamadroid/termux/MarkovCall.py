import Markov as mk
import os
from time import time
import numpy as np

#Main script for the Markov modeling part. Inputs are explained in MaMaStat.py. Generates a csv file with the features per each row.
def main(WHICHSAMPLES,wf,WHICHCLASS,dbs=None,appslist=None):
    PACKETS = []

    with open(WHICHCLASS+'.txt') as packseq:
        for line in packseq:
            PACKETS.append(line.replace('\n',''))
    
    allnodes = PACKETS
    allnodes.append('selfdefined')
    allnodes.append('obfuscated')

    Header = []
    Header.append('filename')
    for i in range(len(allnodes)):
        for j in range(len(allnodes)):
            Header.append(allnodes[i]+'To'+allnodes[j])
    print('Header is long ', len(Header))

    Fintime = []
    dbcounter = 0
    for v in range(len(WHICHSAMPLES)):
        numApps = os.listdir('graphs/'+WHICHSAMPLES[v]+'/')
        DatabaseRes = []
        DatabaseRes.append(Header)

        leng = len(numApps)
        checks = [0,999,1999,2999,3999,4999,5999,6999,7999,8999,9999,10999,11999,12999]
        
        for i in range(len(numApps)):
            if i in checks:
                print('starting ', i+1, ' of ', leng)
            if wf == 'Y':
                with open(WHICHCLASS+'/'+WHICHSAMPLES[v]+'/'+str(numApps[i])) as callseq:
                    specificapp = [line for line in callseq]
            else:
                specificapp = [line for line in dbs[dbcounter][i]]
                    
            Startime = time()
            MarkMat = mk.main(specificapp, allnodes, wf)

            MarkRow = []
            if wf == 'Y':
                MarkRow.append(numApps[i])
            else:
                MarkRow.append(appslist[dbcounter][i])            
            
            for i in range(len(MarkMat)):
                for j in range(len(MarkMat)):
                    MarkRow.append(MarkMat[i][j])            
            
            DatabaseRes.append(MarkRow)
            Fintime.append(time()-Startime)
        
        dbcounter += 1
        
        # Write to CSV file - only one writing block needed
        with open('Features/'+WHICHCLASS+'/'+WHICHSAMPLES[v]+'.csv', 'w') as f:
            for line in DatabaseRes:
                # Convert each element to string, handling numpy types
                cleaned_line = []
                for item in line:
                    if isinstance(item, (np.float64, np.float32, np.int64, np.int32)):
                        cleaned_line.append(str(item.item()))
                    else:
                        cleaned_line.append(str(item))
                f.write(','.join(cleaned_line) + '\n')

