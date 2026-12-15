#!/usr/bin/env python3
"""Small terminal app: NetworkManager and BlueZ remain the system managers."""
import subprocess


def run(args):
    try: subprocess.run(args,check=False)
    except FileNotFoundError: print('Required command is not installed:',args[0])


def main():
    while True:
        print('\nPeripherals\n1  Wi-Fi status / scan\n2  Join Wi-Fi\n3  Saved connections\n4  Bluetooth console\n5  Bluetooth status\n0  Back\n')
        choice=input('Choose: ').strip()
        if choice=='0': return
        if choice=='1': run(['nmcli','device','wifi','list','--rescan','yes'])
        elif choice=='2':
            ssid=input('Network name: ')
            if ssid: run(['sudo','nmcli','--ask','device','wifi','connect',ssid])
        elif choice=='3': run(['nmcli','connection','show'])
        elif choice=='4':
            print('Bluetooth: power on; scan on; devices; pair ADDRESS; trust ADDRESS; connect ADDRESS; quit')
            run(['bluetoothctl'])
        elif choice=='5': run(['bluetoothctl','show'])
        else: print('Choose a number above.')
if __name__=='__main__': main()
