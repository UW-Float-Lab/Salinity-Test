"""
Overview:
  The salinity test script retrieves a pressure, temperature, and salinity sample from the float though the use of 
  an 's s' command. a file is created for each float under the format "floatid_salinity_test.log". The file contains
  the float's apfid, a list of calibration coefficients, P,T,S values along with a timestamp, a table comparing average
  P,T,S values between the float and the reference float(which is established through the first comms port entered),
  and a table comparing the difference in average salinity between all floats that were tested in an nxn grid. 
  Files are logged to an individual float's folder, and graphs are saved to where the script is ran from.

Steps:
  - user enters -p COMx,COMy for coms ports, separated by comma, and -n x for number of trials to be ran
  - script establishes a serial connection with each float, and wakes up floats by running a 'c' command 5 times
  - output is cleared, and script retrieves the float's APFID, and prompts user to verify the float numbers
    - reference float is established as the float on the first coms port which was entered when running the script
  - salinity_test.log file is opened for each float
  - 's c' command is sent to each float, calibration coefficents are written to log file.
  - 's s' command is sent to each float for desired number of trials, and P,T,S values are written to log file along with timestamps
    - Navis and Apex floats are handled differently due to their different output formats
  - once all samples are collected for n number of trials, floats are frozen
  - data is analyzed. Table comparing average P,T,S values between the float and the reference float is written to the float's .log file
    table comparing the difference in average salinity between all floats that were tested in an nxn grid also written to float's log file
    list of floats which were in acceptable vs questionable range for salinity are printed to the terminal
  - salinity and temperature values for each float are plotted on one graph across n number of trials
  - user is prompted to look at the graphs as a reminder
  - files are closed and sent to /net/alace/floatid, graphs are stored locally
"""
#!/usr/bin/env python3
import sys
import time
import os
import serial
import re
import datetime
import numpy as np
import matplotlib.pyplot as plt
from optparse import OptionParser
import shutil
import math
import statistics
import copy
from tabulate import tabulate

"""
Behavior:
    - Creates a serial connection to each float through given coms ports.
    - runs a 'c' command 5 times to wake the float up, 
    - runs an 'n' command on each float to retrieve float APFID.
    - runs an 's c' command to get calibration coefficients for CTDs.  
    - creates a salinity_test.log file for each float, and runs an 's s' command.
    - records salinity values to plot later, and writes all 3 P,T,S values to float file with timestamp
Exceptions:
    - if a 4 digit number is entered, it treats it as a navis float. otherwise, 5 digits are treated as an apex float.
    - user is asked to confirm float numbers to ensure data is being written to the correct files.
Returns:
    - locations: salinity_test.log file for each each float
    - trial_num: number of samples that were collected
    - sal_values: list of salinity values for each float
    - temp_values: list of temperature values for each float
    - pH_Vrs_values: list of pH Vrs values (only for navis floats)
    - Ox_values: list of Oxygen values (only for navis floats)
    - float_nums: list of all float ids
    - navis_float_nums: list of navis float ids
    - time_sleep: list of time elapsed between each sample
    - ctd_only_state: boolean CTD only test true or false 
    - ctd_nums: list of all ctd ids
Parameters:
    - com_ports: ports connected to floats
    - num_tests: number of trials to run
"""
def capture_data(com_ports, num_tests):
    ser_float = []
    dt_string = datetime.datetime.now().strftime("%b%d%y_%H%M%S")
    for i in range(len(com_ports)):

        ser_float.append(serial.Serial(port= com_ports[i], baudrate=9600, bytesize=8,
                    parity='N', stopbits=1, timeout=2, xonxoff=True))
        time.sleep(0.5)

    #c command gives time for float to wake up
    wake_up=5
    print()
    print("waking floats up...")
    for k in range(wake_up):
        for j in range(len(com_ports)):
            ser_float[j].write(b'c')
            ser_float[j].flush()
        time.sleep(1)
        for j in range(len(com_ports)):
            ser_float[j].reset_input_buffer()
        time.sleep(1)

    #retrieves float id
    float_nums = []
    ctd_nums = []
    for i in range(len(com_ports)):
        ser_float[i].write(b'n\r\n')
        time.sleep(1)
        out = ser_float[i].read_all().decode("utf-8", errors="ignore")
        parts = out.split()
        if len(parts)<5:
            print("couldn't connect to float on com port", com_ports[i], ", aborting test")
            sys.exit()
        parts = parts[4]
        float_nums.append(int(parts))
    for i in range(len(com_ports)):
        ser_float[i].write(b's')
        time.sleep(1)
    for i in range(len(com_ports)):
        ser_float[i].write(b'n')
    time.sleep(15)
    for i in range(len(com_ports)):
        out = ser_float[i].read_all().decode("utf-8", errors="ignore")
        parts = out.split()
        for i in range(len(parts)):
            if 'number:' in parts[i]:
                part = parts[i+1].strip('[]')
        ctd_nums.append(int(part))
    ctd_only = input("Is this a CTD only salinities batch? (y/n)").strip().upper()
    if ctd_only == 'N':
        user_check = float_nums.copy()
        user_check[0] = str(user_check[0]) + "(REF)"
        ctd_only_state = False
        check = input("please confirm the float numbers(y/n): " + str(user_check)).strip().upper()
        if check == 'N':
            sys.exit()
        elif check == 'Y':
            print("continuing the script")
        else:
            print("invalid input")
            sys.exit()
    elif ctd_only == 'Y':
        ctd_only_state = True
        user_check = ctd_nums.copy()
        user_check[0] = str(user_check[0]) + "(REF)"
        check = input("please confirm the CTD numbers(y/n): " + str(user_check)).strip().upper()
        if check == 'N':
            sys.exit()
        elif check == 'Y':
            print("continuing the script")
        else:
            print("invalid input")
            sys.exit()
        

    #creates .log file for each float
    locations = []
    files = []
    for i, floats in enumerate(float_nums):
        if ctd_only_state == False:
            if len(str(floats)) == 4:
                locations.append("n" + str(floats) + "_salinity_test" + ".log")
            else:
                locations.append(str(floats) + "_salinity_test"  + ".log")
        else:
            locations.append(str(ctd_nums[i])+"_salinity_test.log")
        files.append(open(locations[i], 'a+'))
        ser_float[i].flush()

    #runs an 's c' command to get calibration coefficients
    for i in range(len(files)):
        files[i].write("APF ID: " + str(float_nums[i]))
        files[i].write("\n")
        files[i].write("\n")
        ser_float[i].reset_input_buffer()
        ser_float[i].write(b's')
        time.sleep(1)
        ser_float[i].write(b'c')
        time.sleep(30)
        out = ser_float[i].read_all().decode("utf-8", errors="ignore")
        out = "\n".join(out.splitlines()[:-1])
        files[i].write(out)
        files[i].write("\n")
        files[i].write("\n")

    sal_values = [[] for k in range(len(float_nums))]
    temp_values = [[] for k in range(len(float_nums))]
    press_values =[[] for k in range(len(float_nums))]
    navis_float_nums = []
    for i in float_nums:
        if len(str(i)) == 4:
            navis_float_nums.append(i)
    pH_Vrs_values = [[] for k in range(len(navis_float_nums))]
    Ox_values = [[] for k in range(len(navis_float_nums))]

    #runs 's s' command to APF controller, 'b' command if navis float
    trial_num = []
    navis_test = False
    for i in float_nums:
        if len(str(i)) == 4:
            navis_test = True
    if navis_test == True:
            print("Navis float detected. taking one sample every 75 seconds for " + str(num_tests) + " samples")
    else:
            print("No Navis float detected. taking one sample every 30 seconds for " + str(num_tests) + " samples")
    for k in range(num_tests):
        print("Sample: %d" % (k+1))
        n = datetime.datetime.now()
        for j in range(len(float_nums)):
            ser_float[j].reset_input_buffer()
            if len(str(float_nums[j])) == 4:
                ser_float[j].write(b'b')
            else:
                ser_float[j].write(b's')
        time.sleep(1)
        for j in range(len(float_nums)):
            if len(str(float_nums[j])) == 5:
                ser_float[j].write(b's')
        if navis_test == True:
            time_sleep = 75
            time.sleep(time_sleep-1)
        else:
            time_sleep = 30
            time.sleep(time_sleep-1)


        #retrieves salinity, temperature, and pressure values. different handling for apex vs navis floats
        for j in range(len(float_nums)):
            out = ser_float[j].read_all().decode("utf-8", errors="ignore")
            parts = re.split(r'[ ,]+', out.strip())
            parts = [p for p in parts if p]
            for i in range(len(parts)):
                if 'decibars' in parts[i]:
                    press_value = float(parts[i-1])
                if parts[i].endswith("db"):
                    press_value = parts[i]
                    press_value = float(press_value.replace('db',''))
                if parts[i].endswith("C"):
                    temp_value = parts[i]
                    temp_value = float(temp_value.replace('C',''))
                    temp_value = round(temp_value,4)
                if 'PSU' in parts[i]:
                    sal_value = parts[i]
                    if ']' in sal_value:
                        sal_value = sal_value.replace(']','')
                    sal_value = sal_value.replace('PSU','')
                    sal_value = sal_value.replace('>','')
                    sal_value = sal_value.strip()
                    sal_value = float(sal_value)
                    sal_value = round(sal_value,4)
            if len(str(float_nums[j])) == 4:
                V_values = [float(p.replace('V','')) for p in parts if p.endswith("V")]
                Ox_value = float([p.replace('us','') for p in parts if p.endswith("us")][0])
                Ox_value = round(Ox_value,3)
                pH_Vrs_value = V_values[1]  # always second V value
                pH_Vrs_value = round(pH_Vrs_value,6)
                d = navis_float_nums.index(float_nums[j])
                Ox_values[d].append(Ox_value)
                pH_Vrs_values[d].append(pH_Vrs_value)


            line = f"    P,T,S: {press_value:.2f} decibars, {temp_value:.4f}C, {sal_value:.4f}PSU"
            if len(str(float_nums[j])) == 4:
                line += (f", {pH_Vrs_value:.6f}V, " f"{Ox_value:.4f}us")
            if ctd_only_state == True:
                print(str(ctd_nums[j]) + " " + str(line))
            else:
                print(str(float_nums[j]) + " " + str(line))
            sal_values[j].append(sal_value)
            temp_values[j].append(temp_value)
            press_values[j].append(press_value)
            #writes P,T,S values to file, along with date and time
            files[j].write('%s ' % n.strftime("%Y-%m-%d-%H:%M:%S"))
            files[j].write(line + '\n')
            files[j].flush()
        trial_num.append(k+1)
        print()

    #freezes floats once all samples are collected
    for k in range(len(com_ports)):
        ser_float[k].write(b'i')
    time.sleep(1)
    for k in range(len(com_ports)):
        ser_float[k].write(b'f')
    time.sleep(2)
    for k in range(len(com_ports)):
        ser_float[k].write(b'y\r\n')

    #runs analyze_data function to compare values against each other, as well as against the reference
    analyze_data(trial_num, sal_values, temp_values, press_values, Ox_values, float_nums,navis_float_nums,files,ctd_nums,ctd_only_state)

    #closes serial connections and files
    for f in files:
        f.close()
    for ser in ser_float:
        ser.close()

    return locations, trial_num, sal_values, temp_values,pH_Vrs_values,Ox_values, float_nums, navis_float_nums,time_sleep,ctd_only_state,ctd_nums

"""
Behavior:
    - plots data using matplotlib. All salinity values for that trial are plotted against the trial number.
    - verifies that user has looked at the graph
    - sends salinity_test.log files to each float's directory in /net/alace
    - if the test is a ctd only test, it sends .log files to the ctdonly directory in /net/alace
Exceptions:
    - creates a CTD only directory if one does not exist already for CTD only tests
Return:
    - none
Parameters:
    - trial_num: list of sample number
    - sal_values: list of salinity values over multiple trials.
    - float nums: list of float ids
    - locations: salinity_test.log file for each each float, to be sent to /net/alace/float_id
    - time_sleep: time 
    - ctd_only_state: boolean CTD only test true or false 
    - ctd_nums: list of all ctd ids

"""
def plot_data_salinity(trial_num, sal_values, float_nums,locations,time_sleep,ctd_only_state,ctd_nums):
    time_elapsed = []
    for i in trial_num:
        times = float(i*(time_sleep/60))
        times = round(times,1)
        time_elapsed.append(times)
    #plots salinity against trial number, x increments of 5
    plt.clf()
    plt.title('salinity test')
    plt.xlabel('time elapsed(minutes)')
    plt.ylabel('salinity')
    colors = ['b', 'g', 'r', 'c', 'm', 'y', 'k']
    if ctd_only_state == False:
        plot_float_nums = [str(num) for num in float_nums]
        plot_float_nums[0] += "(REF)"
        for i in range(len(float_nums)):
            plt.plot(time_elapsed, sal_values[i], marker='o', linestyle='-', color=colors[i], label = f"Float {plot_float_nums[i]}")
    else: 
        plot_ctd_nums = [str(num) for num in ctd_nums]
        plot_ctd_nums[0] += "(REF)"
        for i in range(len(ctd_nums)):
            plt.plot(time_elapsed, sal_values[i], marker='o', linestyle='-', color=colors[i], label = f"CTD {plot_ctd_nums[i]}")
    plt.xticks(time_elapsed[::max(1, len(trial_num)//10)])
    all_values = [val for sublist in sal_values for val in sublist]
    y_min = min(all_values)
    y_max = max(all_values)
    padding = 0.001
    plt.ylim(y_min - padding, y_max + padding)
    plt.legend()
    sal_plot_file = ""
    if ctd_only_state == False:
        for i in range(1,len(float_nums)):
            sal_plot_file += (str(float_nums[i])+"_")
    else:
        for i in range(1,len(ctd_nums)):
            sal_plot_file += (str(ctd_nums[i])+"_")
    plt.savefig(sal_plot_file + "salinity_plot.png", dpi=300)
    path_to_sal_file = sal_plot_file + "salinity_plot.png"
    
    #sends files to /net/alace/floatid
    linux_pc = True
    if linux_pc == True:
        sal_destination_files = []
        plot_destination_files = []
        for filename,float_id,ctd_num in zip(locations, float_nums,ctd_nums):
            if ctd_only_state == False:
                if len(str(float_id)) == 4:
                    sal_destination_files.append(f"/net/navis/{float_id}/{filename}")
                    plot_destination_files.append(f"/net/navis/{float_id}/{path_to_sal_file}")
                else:
                    sal_destination_files.append(f"/net/alace/{float_id}/{filename}")
                    plot_destination_files.append(f"/net/alace/{float_id}/{path_to_sal_file}")
            else:
                directory_name = f"/net/alace/SalTestCTDonly/{ctd_num}"
                try:
                    os.mkdir(directory_name)
                except FileExistsError:
                    hi = 'hi'        
                sal_destination_files.append(f"/net/alace/SalTestCTDonly/{ctd_num}/{filename}")
                plot_destination_files.append(f"/net/alace/SalTestCTDonly/{ctd_num}/{path_to_sal_file}")
        for sal_dest_file,plot_dest_file,og_file in zip(sal_destination_files,plot_destination_files,locations):
            shutil.copyfile(og_file, sal_dest_file)
            shutil.copyfile(path_to_sal_file,plot_dest_file)
            

"""
Behavior:
    - plots temperature data using matplotlib. All temperature values for that trial are plotted against the trial number.
    - verifies that user has looked at the graph
    - saves temperature .log files locally temporarily
Exceptions:
    - none
Return:
    - none
Parameters:
    - trial_num: list of sample number
    - sal_values: list of salinity values over multiple trials.
    - float nums: list of float ids
    - locations: list of destinations for files
    - time_sleep: list containing time elapsed between each sample
    - ctd_only_state: boolean CTD only test true or false
    - ctd_nums: list of all ctd ids
"""
def plot_data_temperature(trial_num, temp_values, float_nums,locations,time_sleep, ctd_only_state, ctd_nums):
    #plots temperature against trial number
    time_elapsed = []
    for i in trial_num:
        times = float(i*(time_sleep/60))
        times = round(times,1)
        time_elapsed.append(times)
    plt.clf()
    plt.title('temperature test')
    plt.xlabel('time elapsed(minutes)')
    plt.ylabel('temperature')
    colors = ['b', 'g', 'r', 'c', 'm', 'y', 'k']
    if ctd_only_state == False:
        plot_float_nums = [str(num) for num in float_nums]
        plot_float_nums[0] += "(REF)"
        for i in range(len(float_nums)):
            plt.plot(time_elapsed, temp_values[i], marker='o', linestyle='-', color=colors[i], label = f"Float {plot_float_nums[i]}")
    else: 
        plot_ctd_nums = [str(num) for num in ctd_nums]
        plot_ctd_nums[0] += "(REF)"
        for i in range(len(ctd_nums)):
            plt.plot(time_elapsed, temp_values[i], marker='o', linestyle='-', color=colors[i], label = f"CTD {plot_ctd_nums[i]}")
    plt.xticks(time_elapsed[::max(1, len(trial_num)//10)])
    all_values = [val for sublist in temp_values for val in sublist]
    y_min = min(all_values)
    y_max = max(all_values)
    padding = 0.01 * (y_max - y_min)
    plt.ylim(y_min - padding, y_max + padding)
    plt.legend()

    #creates destinations for log files
    temp_plot_file = "" 
    if ctd_only_state == False:
        for i in range(1,len(float_nums)):
            temp_plot_file += (str(float_nums[i])+"_")
    else:
        for i in range(1,len(ctd_nums)):
            temp_plot_file += (str(ctd_nums[i])+"_")
    plt.savefig(temp_plot_file + "temp_plot.png", dpi=300)
    path_to_temp_file = temp_plot_file + "temp_plot.png"
    plot_destination_files = []
    for float_id,ctd_num in zip(float_nums,ctd_nums):
        if ctd_only_state == False:
            if len(str(float_id)) == 4:
                plot_destination_files.append(f"/net/navis/{float_id}/{path_to_temp_file}")
            else:
                plot_destination_files.append(f"/net/alace/{float_id}/{path_to_temp_file}")
        else:
            plot_destination_files.append(f"/net/alace/SalTestCTDonly/{ctd_num}/{path_to_temp_file}")
        print()
    for plot_dest_file in plot_destination_files:
        print(plot_dest_file)
        shutil.copyfile(path_to_temp_file,plot_dest_file)

    #
    while True:
        answer = input("Please view the saved images. Does this graph look ok? [yes/no] ")
        if answer == 'yes':
            break
        elif answer == 'no':
            print("don't be so salty bruh")
            break
        else:
            print("Please enter yes or no.")
    plt.close()

"""
Behavior:
    - plots pH data using matplotlib. All pH values for that trial are plotted against the time elapsed in minutes.
    - saves pH .log in the navis float directory
Exceptions:
    - none
Return:
    - none
Parameters:
    - trial_num: list of sample number
    - sal_values: list of salinity values over multiple trials.
    - float nums: list of float ids
    - time_sleep: list containing time elapsed between each sample
    - ctd_only_state: boolean CTD only test true or false
    - ctd_nums: list of all ctd ids
"""
def plot_data_pH_Vrs(trial_num, pH_Vrs_values, navis_float_nums,time_sleep):
    #plots temperature against trial number
    time_elapsed = []
    for i in trial_num:
        times = float(i*(time_sleep/60))
        times = round(times,1)
        time_elapsed.append(times)
    plt.clf()
    plt.title('pH Vrs test')
    plt.xlabel('time elapsed(minutes)')
    plt.ylabel('pH(Vrs)')
    colors = ['b', 'g', 'r', 'c', 'm', 'y', 'k']
    plot_float_nums = [str(num) for num in navis_float_nums]
    plot_name = ''
    for i in range(len(navis_float_nums)):
        plot_name += (str(navis_float_nums[i]) + '_')
        plt.plot(time_elapsed, pH_Vrs_values[i], marker='o', linestyle='-', color=colors[i], label = f"Float {plot_float_nums[i]}")
    plt.xticks(time_elapsed[::max(1, len(trial_num)//10)])
    all_values = [val for sublist in pH_Vrs_values for val in sublist]
    y_min = min(all_values)
    y_max = max(all_values)
    padding = 0.01 * (y_max - y_min)
    plt.ylim(y_min - padding, y_max + padding)
    plt.legend()
    pH_plot_file = "" 
    for i in range(1,len(navis_float_nums)):
        pH_plot_file += (str(navis_float_nums[i])+"_")
    plt.savefig(pH_plot_file + "pH_plot.png", dpi=300)
    path_to_pH_file = pH_plot_file + "pH_plot.png"
    plot_destination_files = []
    for float_id in navis_float_nums:
        plot_destination_files.append(f"/net/navis/{float_id}/{path_to_pH_file}")
    for plot_dest_file in plot_destination_files:
        shutil.copyfile(path_to_pH_file,plot_dest_file)
    plt.close()

"""
Behavior:
    - plots Oxygen data using matplotlib. All Oxygen values for that trial are plotted against the time elapsed in minutes.
    - saves oxygen .log in the navis float directory
Exceptions:
    - none
Return:
    - none
Parameters:
    - trial_num: list of sample number
    - sal_values: list of salinity values over multiple trials.
    - float nums: list of float ids
    - time_sleep: list containing time elapsed between each sample
    - ctd_only_state: boolean CTD only test true or false
    - ctd_nums: list of all ctd ids
"""
def plot_data_oxygen(trial_num, Ox_values, navis_float_nums,time_sleep):
    #plots oxygen against time elapsed
    time_elapsed = []
    for i in trial_num:
        times = float(i*(time_sleep/60))
        times = round(times,1)
        time_elapsed.append(times)
    plt.clf()
    plt.title('Oxygen test')
    plt.xlabel('time elapsed(minutes)')
    plt.ylabel('Ox')
    colors = ['b', 'g', 'r', 'c', 'm', 'y', 'k']
    plot_float_nums = [str(num) for num in navis_float_nums]
    plot_name = ''
    for i in range(len(navis_float_nums)):
        plot_name += (str(navis_float_nums[i]) + '_')
        plt.plot(time_elapsed, Ox_values[i], marker='o', linestyle='-', color=colors[i], label = f"Float {plot_float_nums[i]}")
    plt.xticks(time_elapsed[::max(1, len(trial_num)//10)])
    all_values = [val for sublist in Ox_values for val in sublist]
    y_min = min(all_values)
    y_max = max(all_values)
    padding = 0.01 * (y_max - y_min)
    plt.ylim(y_min - padding, y_max + padding)
    plt.legend()
    Ox_plot_file = "" 
    for i in range(1,len(navis_float_nums)):
        Ox_plot_file += (str(navis_float_nums[i])+"_")
    plt.savefig(Ox_plot_file + "Oxygen_plot.png", dpi=300)
    path_to_Ox_file = Ox_plot_file + "Oxygen_plot.png"
    plot_destination_files = []
    for float_id in navis_float_nums:
        plot_destination_files.append(f"/net/navis/{float_id}/{path_to_Ox_file}")
    for plot_dest_file in plot_destination_files:
        shutil.copyfile(path_to_Ox_file,plot_dest_file)
    plt.close()


"""
Behavior:
    - float on the first coms port that was entered is set as the reference float
    - calculates reference float's average P,T,S, as well as standard deviation
    - loops through each float, calculates average P,T,S for that float as well as standard deviation
    - creates a table comparing the float to the reference float, which is then written to the .log file
    - creates a table comparing the difference in average salinity values between every float, this table 
        is written to each float's .log file
    - prints list of floats in acceptable vs questionable ranges to terminal
Exceptions:
    - none
Return:
    - none
Parameters:
    - trial_num: list of sample number
    - sal_values: list of salinity values over multiple trials.
    - temp_values: list of temperature values over multiple trials.
    - press_values: list of pressure values over multiple trials
    - Ox_values: list of oxygen values over multiple trials
    - float_nums: list of all float ids
    - navis_float_nums: list of navis float ids
    - ctd_nums: list of all ctd ids
    - ctd_only_state: boolean CTD only test true or false
"""
def analyze_data(trial_num, sal_values,temp_values,press_values,Ox_values, float_nums, navis_float_nums,files,ctd_nums,ctd_only_state):
    salinity_averages = []
    questionable = []
    way_off = []
    acceptable = []
    print()

    #calculates values for reference float
    trial_count = len(trial_num)
    sal_ref_average = (sum(sal_values[0])/trial_count)
    salinity_averages.append(sal_ref_average)
    temp_ref_average = (sum(temp_values[0])/trial_count)
    press_ref_average = (sum(press_values[0])/trial_count)
    sal_ref_std_dev = np.std(sal_values[0])
    temp_ref_std_dev = np.std(temp_values[0])
    press_ref_std_dev = np.std(press_values[0])

    #loops through each float that is not reference float, and compares it against the reference float
    for i in range(1,len(files)):
        if ctd_only_state == False:
            print("float: " + str(float_nums[i]))
            chart_header = float_nums.copy()
        else:
            print("CTD: " + str(ctd_nums[i]))
            chart_header = ctd_nums.copy()
        data = []
        gap = "  "
        sal_test_average = (sum(sal_values[i])/trial_count)
        salinity_averages.append(sal_test_average)
        temp_test_average = (sum(temp_values[i])/trial_count)
        press_test_average = (sum(press_values[i])/trial_count)
        sal_test_std_dev = np.std(sal_values[i])
        temp_test_std_dev = np.std(temp_values[i])
        press_test_std_dev = np.std(press_values[i])
        format_samples = [trial_count,trial_count,trial_count,gap,gap,trial_count,trial_count,trial_count,]
        data.append(format_samples)
        format_mean = [press_ref_average,temp_ref_average,sal_ref_average,gap,gap,press_test_average,temp_test_average,sal_test_average]
        data.append(format_mean)
        format_std_dev = [press_ref_std_dev,temp_ref_std_dev,sal_ref_std_dev,gap,gap,press_test_std_dev,temp_test_std_dev,sal_test_std_dev]
        data.append(format_std_dev)
        top_headers = ["Pref", "Tref", "Sref", "","", "P", "T", "S"]
        files[i].write("\n")
        files[i].write((tabulate(data, headers=top_headers, showindex=["Samples", "Mean", "Std Dev"],tablefmt="plain",
        colalign=("left", "right", "right", "right","center", "center", "right", "right", "right"))))
        print((tabulate(data, headers=top_headers, showindex=["Samples", "Mean", "Std Dev"],tablefmt="plain",
        colalign=("left", "right", "right", "right","center", "center", "right", "right", "right"))))
        print()
        print()
        diff = abs(sal_test_average - sal_ref_average)
        if diff > 0.008:
            way_off.append(chart_header[i])
        elif 0.005 < diff <= 0.008:
            questionable.append(chart_header[i])
        else:
            acceptable.append(chart_header[i])
        
    header = chart_header.copy()
    header[0] = str(header[0]) + "(REF)"
    outer = []
    print("average salinity difference(horizontal-vertical): ")
    for i in range(len(chart_header)):
        inner = []
        for second_layer in range(len(chart_header)):
            difference = salinity_averages[i] - salinity_averages[second_layer]
            difference = round(difference, 4)
            inner.append(difference)
        outer.append(inner)
    print((tabulate(outer, headers = header, showindex = header, tablefmt = "plain")))
    for i in range(len(files)):
        files[i].write("\n")
        files[i].write("\n")
        files[i].write("average salinity difference(horizontal-vertical): ")
        files[i].write("\n")       
        files[i].write(tabulate(outer, headers = header, showindex = header, tablefmt = "plain"))
    print()
    if ctd_only_state == False:
        print("floats in acceptable salinity range(x < 0.005): " + str(acceptable))
        print("floats in questionable salinity range(0.005 < x < 0.008): " + str(questionable))
        print("floats with salinities that are way off(x>0.008): " + str(way_off))
    else:
        print("CTDs in acceptable salinity range(x < 0.005): " + str(acceptable))
        print("CTDs in questionable salinity range(0.005 < x < 0.008): " + str(questionable))
        print("CTDs with salinities that are way off(x>0.008): " + str(way_off))
    print()
    if navis_float_nums:
        for i, navis_id in enumerate(navis_float_nums):
            oxygen_data = Ox_values[i]
            trials = len(oxygen_data)

            if trials < 10:
                print(f"Not enough oxygen data to compute noise for n{navis_id}")
                continue

            segment_stds = []
            # step in windows of 10 samples
            for j in range(0, trials, 10):
                window = oxygen_data[j:j+10]
                if len(window) == 10:
                    segment_stds.append(np.std(window))

            if segment_stds:
                average_Ox_std = sum(segment_stds) / len(segment_stds) * 1000
                print(f"noise in n{navis_id} oxygen sensor: {average_Ox_std:.6f} nanoseconds")
            else:
                print(f"No full 10-sample windows for n{navis_id}")

if __name__ == "__main__":
    parser = OptionParser()
    parser.add_option("-p", "--ports", type="string", dest="ports", help="Comma-separated list of COM ports, e.g. COM1,COM2")
    parser.add_option("-n", type="string", dest="num_tests", help = "number of trials you would like to run")
    (options, args) = parser.parse_args()

    if not options.ports:
        print("Please provide --ports options")
        exit(1)
    if not options.num_tests:
        print("please provide -n option for number of tests")

    ports = options.ports.split(",")
    num_tests = int(options.num_tests)

    print("Ports:", ports)
    print("Number of trials:", num_tests)
    print()
    
    locations,trial_num, sal_values, temp_values,pH_Vrs_values,Ox_values, float_nums,navis_float_nums,time_sleep,ctd_only_state,ctd_nums = capture_data(ports, num_tests)
    if navis_float_nums: 
        plot_data_pH_Vrs(trial_num,pH_Vrs_values, navis_float_nums,time_sleep)
        plot_data_oxygen(trial_num, Ox_values, navis_float_nums,time_sleep)
    plot_data_salinity(trial_num,sal_values,float_nums,locations,time_sleep,ctd_only_state,ctd_nums)
    plot_data_temperature(trial_num, temp_values, float_nums,locations,time_sleep,ctd_only_state,ctd_nums)

