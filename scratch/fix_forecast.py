with open('app/services/forecast_service.py', 'r', encoding='utf-8') as f:
    text = f.read()

t = '"Tallos_Proyectados": int(tallos_est)\n                                    })\n        except Exception as e_enr:'
r = '"Tallos_Proyectados": int(tallos_est)\n                                    })\n                        except Exception:\n                            continue\n        except Exception as e_enr:'

if t in text:
    with open('app/services/forecast_service.py', 'w', encoding='utf-8') as f:
        f.write(text.replace(t, r, 1))
    print('SUCCESS')
else:
    print('FAILED')

