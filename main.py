import re
import pdfplumber
import pandas as pd
import numpy as np
from sys import exit
from unicodedata import normalize

def text_normalize(text):
    text = normalize(
        "NFKC",
        text
    )

    text = (
        text
        .replace("ي","ی")
        .replace("ك","ک")
    )
    return text

class ShahrBankParser:

    def __inti__(self):
        pass

    def setAttributes(self,src_num:str,src_name:str,pdfs:list,card_num:str = "N/A"):
        self.src_num = src_num
        self.pdfs = pdfs
        self.src_name = src_name
        self.card_num = card_num

    def fix_text(self,text: str) -> str:
        number_pattern = r'\d+(?:[\/\.\-]\d+)*'

        tokens = []
        try:
        # split into number blocks and non-number blocks
            for part in re.findall(f'{number_pattern}|[^\d]+|IR[\d+]', text):
                tokens.append(part)
        except TypeError as e:
            return "wrong format"
        # reverse only non-number tokens
        for i, t in enumerate(tokens):
            if not re.fullmatch(number_pattern, t):
                tokens[i] = t[::-1]

        return ''.join(tokens[::-1])

    def read_pdf(self,text) -> list:
        all_tables = []
        with pdfplumber.open(text) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for t in tables:
                    df = pd.DataFrame(t)
                    all_tables.append(df)
        
        return pd.concat(all_tables,ignore_index=True)


    def extract_imp_num(self,text:str,src_num:int):
        
        extract_pattern = r"(?<!\d)\d{5,19}(?!\d)|IR\d+"
        extracted = re.findall(extract_pattern,text)
        if extracted:
            for ex in extracted:
                if ex != src_num:
                    return ex
        return None

    def extract_from_descrp(self,text:str,src_num:str,unfx_text:str):
        dst_num = "نامشخص"
        dst_name = "نامشخص"
        reason = "نامشخص"

        if "ﺿﻤﺎﻧﺖ ﻧﺎﻣﻪ" in text:
            reason = "ضمانت نامه"
            zem_num = self.extract_imp_num(text,src_num)
            if zem_num is not None:
                reason = zem_num + reason
        elif "ﻣﺼﺮف ﮐﺎرت ﺷﺮﮐﺘﻲ" in text:
            reason = "مصرف کارت شرکتی"
            pass
        elif "ﺑﺮداﺷﺖ ﮐﻠﻲ" in text:
            reason = "برداشت کلی"
        elif "اﻧﺘﻘﺎل وﺟﻪ" in text:
            dst_num = self.extract_imp_num(text,src_num)
            reason = "انتقال وجه"
            if dst_num is None:
                dst_num = "نامشخص"

        if "ﮔﻴﺮﻧﺪﻫ" in text:
                word = "ﮔﻴﺮﻧﺪﻫ" 
                i = text.rindex(word)
                l = text.rindex("-")
                dst_name = text[i+len(word):l]

        if "ﮐﺎرﻣﺰد"  in text:
            if any(c.isdigit() for c in text):
                t = ""
                for c in text:
                    if c.isdigit():
                        t += c
                reason = "کارمزد" + " " + "ضمانت نامه" + " " + t
            else:
                if reason != "ضمانت نامه":
                    reason = "کارمزد"
            if "ﺍﻧﺘﻘﺎﻝ ﮐﺎﺭﺕ" in text:
                reason = "انتقال کارت"
                en = self.extract_num(unfx_text)
                for n in en:
                    if n != self.card_num:
                        if n == self.src_num:
                            continue
                        elif n != self.src_num:
                            dst_num = n
        return dst_num,dst_name,reason
                
    def cycle_descrp(self,series:pd.Series):
        descrp = [[],[],[]]
        for x in series:
            for lst,value in zip(descrp,self.extract_from_descrp(self.fix_text(x),self.src_num,x)):
                if value is not None:
                    lst.append(text_normalize(value))
                else:
                    lst.append("None")
        return descrp

    def get_date(self,text:str):
        date_pattern = r"\d{4}\/\d{2}\/\d{2}"
        
        try:
            matc = re.search(date_pattern,text)
        except Exception as E:
            return "wrong date"
                    
        if matc:
            return matc.group()
        return None

    def convert_number(self,series:pd.Series):
        return pd.to_numeric(series.str.replace(',','',regex=True))

    def create_amount(self,series1:pd.Series,series2:pd.Series):
        return np.where(series1 > 0, series1,series2)
    
    def create_t_type(self,series1:pd.Series):
        return np.where(series1 > 0,"برداشت","واریز")

    def extract_num(self,text:str):
        nums = []
        tnum = []
        num =0 
        while (num < len(text)):
            while num < len(text) and not text[num].isdigit():
                num += 1

            while num < len(text) and text[num].isdigit():
                tnum.append(text[num])
                num += 1
            
            if tnum != []:
                if "IR" in text:
                    nums.append("IR"+"".join(tnum))
                else:
                    nums.append("".join(tnum))
                tnum = [] 
        
        return nums

    
    def parse(self):
        result = list()

        for pdf in self.pdfs:
            temp = pd.DataFrame()
            df = self.read_pdf(pdf)
            temp["date"] = df[9].apply(self.get_date)
            temp["src_num"] = list(self.src_num for _ in range(len(temp["date"])))
            temp["src_name"] = list(self.src_name for _ in range(len(temp["date"])))
            temp["card_num"] = list(self.card_num for _ in range(len(temp["date"])))
            desc_lists = self.cycle_descrp(df[8])
            temp["dst_num"] = desc_lists[0]
            temp["dst_name"] = desc_lists[1]
            temp["reason"] = desc_lists[2]
            temp["b_type"] = list("شهر" for _ in range(len(temp["date"])))
            temp["amount"] = self.create_amount(self.convert_number(df[6]),self.convert_number(df[7]))
            temp["t_type"] = self.create_t_type(self.convert_number(df[6]))
            temp2 = df[8].apply(self.fix_text)
            for i,x in enumerate(temp2):
                temp.loc[i,["description"]] = text_normalize(re.sub('\\n',' ',x))
            result.append(temp)
        else:
            end_df:pd.DataFrame = pd.concat(result,ignore_index=True)
            end_df = end_df.sort_values(by=["date"])
            return end_df.reset_index(drop=True)


class ParsianBankParser:

    def __init__(self):
        pass

    def setAttributes(self,src_num:str,src_name:str,pdfs:str,card_num:str = "N/A"):
        self.src_num = src_num
        self.src_name = src_name
        self.pdfs = pdfs
        self.card_num = card_num


    def read_pdf(self,text:str) -> list:
        all_tables = []
        with pdfplumber.open(text) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for t in tables:
                    df = pd.DataFrame(t)
                    all_tables.append(df)
        
        return self.fix_tables(all_tables)

    def fix_tables(self,df:list):
        for i in df:
            for j in range(len(i[0])):
                if "ﺷﺮﺡ ﺳﻨﺪ" in self.fix_text(i[0][j]):
                    i.drop(j,inplace=True)

        for i in df:
            i.drop(0,inplace=True)
        
        return pd.concat(df,ignore_index=True)

    def get_date(self,text:str):
        date_pattern = r"\d{4}\/\d{2}\/\d{2}"
        new_text = re.sub('\\n','',text)

        try:
            matc = re.search(date_pattern,new_text)
        except Exception as e:
            return "Wrong format"
        if matc:
            return matc.group()
        return None

    def fix_text(self,text: str) -> str:
        number_pattern = r'\d+(?:[\/\.\-]\d+)*'

        tokens = []
        
        # split into number blocks and non-number blocks
        
        try:
            for part in re.findall(f'{number_pattern}|[^\d]+|IR[\d+]', text):
                tokens.append(part)
        except TypeError:
            return "wrong format"
        # reverse only non-number tokens
        for i, t in enumerate(tokens):
            if not re.fullmatch(number_pattern, t):
                tokens[i] = t[::-1]

        return ''.join(tokens[::-1])
    
    def extract_imp_num(self,text:str,src_num:int):
        
        extract_pattern = r"(?<!\d)\d{5,19}(?!\d)|IR\d+"
        extracted = re.findall(extract_pattern,text)
        if extracted:
            for ex in extracted:
                if ex != src_num:
                    return ex
        return None
    
    def acc_num(self,src_num:str,dst_num:str):
        return len(src_num) == len(dst_num)
    
    def extract_acc_num(self,text:str,src_num:int):
        
        extract_pattern = r"(?<!\d)\d{5,19}(?!\d)|IR\d+" 
        extracted = re.findall(extract_pattern,text)
        if extracted:
            for ex in extracted:
                if ex != src_num and self.acc_num(self.src_num,ex):
                    return ex
        return None

    def extract_ir(self,text:str,src_num:str):    
        extract_pattern = r"(?<!\d)\d{5,19}(?!\d)|IR\d+" 
        extracted = re.findall(extract_pattern,text)
        if extracted:
            return "".join(extracted)


    def extract_from_descrp(self,text:str,src_num:str,unfx_text:str):
        dst_num = "نامشخص"
        dst_name = "نامشخص"
        reason = "نامشخص"

        if "IR" in text:
            dst_num = self.extract_ir(text,src_num)
        text = self.fix_text(text)

        if ("ﮐﺎﺭﻣﺰﺩ" in text and "ﭘﯿﮕﯿﺮﯼ" in text):
            reason = "کارمزد"
        elif "ﮐﺎﺭﻣﺰﺩ" in text and any(c.isdigit() for c in text) and"ﺗﺮﺍﮐﻨﺶ" not in text:
                t = ""
                for c in text:
                    if c.isdigit():
                        t += c
                reason = "کارمزد" + " " + "ضمانت نامه" + " " + t
        elif reason == "نامشخص":
            if reason != "ضمانت نامه":
                reason = "کارمزد"

        if "ﺭﺍﻫﺪﺍﺭﻱ ﻭ ﺣﻤﻞ ﻭ ﻧﻘﻞ ﺟﺎﺩﻩ" in text:
            reason = "راهداری"

        if "ﺿﻤﺎﻧﺖ ﻧﺎﻣﻪ" in text:
            reason = "ضمانت نامه"
            zem_num = self.extract_imp_num(text,src_num)
            if zem_num is not None:
                reason = zem_num +" "+ reason
        elif "ﻣﺼﺮف ﮐﺎرت ﺷﺮﮐﺘﻲ" in text:
            reason = "مصرف کارت شرکتی"
            pass
        elif "ﺑﺮداﺷﺖ ﮐﻠﻲ" in text:
            reason = "برداشت کلی"
        elif "اﻧﺘﻘﺎل وﺟﻪ" in text:
            dst_num = self.extract_imp_num(text,src_num)
            reason = "انتقال وجه"
            if dst_num is None:
                dst_num = "نامشخص"

        if "ﺍﻧﺘﻘﺎﻝ ﺍﺯ ﮐﺎﺭﺕ" in text:
            reason = "انتقال کارت"
            en = self.extract_num(unfx_text)
            for n in en:
                if n != self.card_num:
                    if n == self.src_num:
                        continue
                    elif n != self.src_num:
                        dst_num = n

        if "ﮔﻴﺮﻧﺪﻫ" in text:
                reason = "نامشخص"
                word = "ﮔﻴﺮﻧﺪﻫ" 
                i = text.rindex(word)
                l = text.rindex("-")
                dst_name = text[i+len(word):l]

        if "ﺍﻧﺘﻘﺎﻟﯽ" in text:
            reason = "انتقال وجه"
            dst_num = self.extract_acc_num(text,src_num)
            
        if "ﺗﺮﺍﮐﻨﺶ" in text:
            reason = "نامشخص"
            if "IR" not in text:
                dst_num = self.extract_imp_num(text,src_num)


        # if "ﻧﺎﻡ" in text:
        #     reason = "نامشخص"
        #     word = "ﻧﺎﻡ"
        #     i = text.rindex(word)
        #     l = text.rindex("ﺷﺒﺎ")
        #     dst_name = text[i+len(word) + 1 :l]

        if "ﻭﺻﻮﻝ ﺗﺴﻬﯿﻼﺕ" in text:
            num = self.extract_imp_num(text,src_num)
            reason = "وصول تسهیلات" + " " + num
            # t = text.index("/")
            # dst_name = text[t+2:]

        if "ﺳﻮﺩ ﻋﻠﯽ ﺍﻟﺤﺴﺎﺏ" in text:
            reason = "سود علی الحساب"

            num = self.extract_imp_num(text,src_num)
            if num:
                dst_num = num


        
        return dst_num,dst_name,reason
    
    def convert_number(self,series:pd.Series):
        l = []
        for i in range(len(series)):
            temp = re.sub('\\n','',series[i])
            if temp == '':
                l.append(0)
            else:
                l.append(int(re.sub(',','',temp)))
        
        return pd.Series(l)

    def create_amount(self,series1:pd.Series,series2:pd.Series):
        return np.where(series1 > 0, series1,series2)
    
    def create_t_type(self,series1:pd.Series):
        return np.where(series1 > 0,"واریز","برداشت")
    
    def parse(self):
        result = list()

        for pdf in self.pdfs:
            temp = pd.DataFrame()
            df = self.read_pdf(pdf)
            temp["date"] = df[10].apply(self.get_date)
            temp["src_num"] = list(self.src_num for _ in range(len(temp["date"])))
            temp["src_name"] = list(self.src_name for _ in range(len(temp["date"])))
            temp["card_num"] = list(self.card_num for _ in range(len(temp["date"])))
            desc_lists = self.cycle_descrp(df[11])
            temp["dst_num"] = desc_lists[0]
            temp["dst_name"] = desc_lists[1]
            temp["reason"] = desc_lists[2]
            temp["b_type"] = list("پارسیان" for _ in range(len(temp["date"])))
            temp["amount"] = self.create_amount(self.convert_number(df[3]),self.convert_number(df[4]))
            temp["t_type"] = self.create_t_type(self.convert_number(df[3]))
            temp2 = df[11].apply(self.fix_text)
            for i,x in enumerate(temp2):
                temp.loc[i,["description"]] = text_normalize(re.sub('\\n',' ',x))
                # temp.loc[i,["description"]] = "\n".join(reversed(x.split("\n")))

            result.append(temp)
        else:
            end_df:pd.DataFrame = pd.concat(result,ignore_index=True)
            end_df = end_df.sort_values(by=["date"])
            return end_df.reset_index(drop=True)
    
    def extract_num(self,text:str):
        nums = []
        tnum = []
        num =0 
        while (num < len(text)):
            while num < len(text) and not text[num].isdigit():
                num += 1

            while num < len(text) and text[num].isdigit():
                tnum.append(text[num])
                num += 1
            
            if tnum != []:
                if "IR" in text:
                    nums.append("IR"+"".join(tnum))
                else:
                    nums.append("".join(tnum))
                tnum = [] 
        
        return nums


    def cycle_descrp(self,series:pd.Series):
        descrp = [[],[],[]]
        for x in series:
            for lst,value in zip(descrp,self.extract_from_descrp(x,self.src_num,x)):
                if value is not None:
                    lst.append(text_normalize(value))
                else:
                    lst.append("None")
        return descrp
    

class TejaratParser:
    def __init__(self):
        pass

    def setAttributes(self,src_num:str,src_name:str,pdfs,card_num:str = "N/A"):
        self.src_num = src_num
        self.src_name = src_name
        self.pdfs = pdfs
        self.card_num = card_num

    def read_pdf(self,text:str) -> list:
        all_tables = []
        with pdfplumber.open(text) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for t in tables:
                    df = pd.DataFrame(t)
                    all_tables.append(df)
        
        return self.fix_tables(all_tables[3:])
    
    def fix_tables(self,df:list):
        fixed_tables = []
        for t in df:
            fixed_tables.append(t[1:])
        else:
            return pd.concat(fixed_tables,ignore_index=True)
    
    def fix_text(self,text: str) -> str:
        number_pattern = r'\d+(?:[\/\.\-]\d+)*'

        tokens = []
        
        # split into number blocks and non-number blocks
        
        try:
            for part in re.findall(f'{number_pattern}|[^\d]+|IR[\d+]', text):
                tokens.append(part)
        except TypeError:
            return "wrong format"
        # reverse only non-number tokens
        for i, t in enumerate(tokens):
            if not re.fullmatch(number_pattern, t):
                tokens[i] = t[::-1]

        return ''.join(tokens[::-1])

    def extract_num(self,text:str):
        nums = []
        tnum = []
        num =0 
        while (num < len(text)):
            while num < len(text) and not text[num].isdigit():
                num += 1

            while num < len(text) and text[num].isdigit():
                tnum.append(text[num])
                num += 1
            
            if tnum != []:
                if "IR" in text:
                    nums.append("IR"+"".join(tnum))
                else:
                    nums.append("".join(tnum))
                tnum = [] 
        
        return nums

    
    def extract_from_desc(self,unfx_text:str,text:str,k:bool):
        reason = "نامشخص"
        dst_num = "نامشخص"
        dst_name = "نامشخص"

        if k:
            reason = "کارمزد"

        if "ﺗﺴﻮﻳﻪ ﺣﺴﺎﺏ" in text:
            reason = "تسویه حساب"

        
        if "ﮐﺎﺭﻣﺰﺩ" in text:
            reason = "کارمزد"

        if "ﺍﻧﺘﻘﺎﻝ ﮐﺎﺭﺕ" in text:
            reason = "انتقال کارت"
            en = self.extract_num(unfx_text)
            for n in en:
                if n != self.card_num:
                    if n == self.src_num:
                        continue
                    elif n != self.src_num:
                        dst_num = n

        if "ﺍﻧﺘﻘﺎﻝ ﺍﺯﺣﺴﺎﺏ" in text:
            reason = "انتقال حساب"
            en = self.extract_num(unfx_text)
            for n in en:
                if int(n) != int(self.src_num):
                    dst_num = n

        if "ﺍﻧﺘﻘﺎﻝ ﭘﺎﺍ" in text:
            reason = "انتقال پاا"
            en = self.extract_num(unfx_text)
            for n in en:
                    dst_num = n
                    break

        if "ﺍﻧﺘﻘﺎﻝ ﺑﯿﻦ ﺑﺎﻧﮑﻲ ﺳﺎﻣﺎﻧﻪ ﭘﺎﻳﺎ" in text:
            reason = "انتقال پایا"
            en = self.extract_num(unfx_text)
            for n in en:
                    dst_num = n
                    break
        
        if "ﺍﻧﺘﻘﺎﻝ ﺳﺎﻣﺎﻧﻪ ﺳﺎﺗﻨﺎ" in text:
            reason = "انتقال ساتنا"
            en = self.extract_num(unfx_text)
            for n in en:
                    dst_num = n
                    break

        if "ﺍﺻﻞ ﻭﺟﻪ ﺷﺎﺭﮊ" in text:
            reason = "شارژ"

        if "ﺧﺮﻳﺪ ﺍﺯﺩﺭﮔﺎﻩ" in text:
            reason = "خرید"
        if "ﭘﺮﺩﺍﺧﺖ ﻗﺒﺾ" in text:
            reason = "پرداخت قبض"


        return reason, dst_num,dst_name
    
    def create_amount(self,series1:pd.Series,series2:pd.Series):
        return np.where(series1 > 0, series1,series2)

    def create_t_type(self,series1:pd.Series):
        return np.where(series1 > 0,"واریز","برداشت")
    

    def cycle_descrp(self,series:pd.Series,series2:pd.Series):
        descrp = [[],[],[]]
        k = False
        for x,y in zip(series,series2):
            t = self.fix_text(y)
            if "ﮐﺎﺭﻣﺰﺩ" in t:
                k = True
            for lst,value in zip(descrp,self.extract_from_desc(x,self.fix_text(x),k)):
                if value is not None:
                    lst.append(text_normalize(value))
                else:
                    lst.append("None")
        return descrp
    
    def convert_number(self,series:pd.Series):
        l = []
        for i in range(len(series)):
            temp = re.sub('\\n','',series[i])
            if temp == '':
                l.append(0)
            else:
                l.append(int(re.sub(',','',temp)))
        
        return pd.Series(l)
    
    def parse(self):
        result = list()

        for pdf in self.pdfs:
            temp = pd.DataFrame()
            df = self.read_pdf(pdf)
            temp["date"] = df[13]
            temp["src_num"] = list(self.src_num for _ in range(len(temp["date"])))
            temp["src_name"] = list(self.src_name for _ in range(len(temp["date"])))
            temp["card_num"] = list(self.card_num for _ in range(len(temp["date"])))
            desc_lists = self.cycle_descrp(df[6],df[5])
            temp["reason"] = desc_lists[0]
            temp["dst_num"] = desc_lists[1]
            temp["dst_name"] = desc_lists[2]
            temp["b_type"] = list("تجارت" for _ in range(len(temp["date"])))
            temp["amount"] = self.create_amount(self.convert_number(df[9]),self.convert_number(df[10]))
            temp["t_type"] = self.create_t_type(self.convert_number(df[9]))
            temp2 = df[6].apply(self.fix_text)
            for i,x in enumerate(temp2):
                temp.loc[i,["description"]] = text_normalize("\n".join(reversed(x.split("\n"))))
            result.append(temp)
        else:
            end_df:pd.DataFrame = pd.concat(result,ignore_index=True)
            end_df = end_df.sort_values(by=["date"])
            return end_df.reset_index(drop=True)


        






    

        
    

    



if __name__ == "__main__":
    pass