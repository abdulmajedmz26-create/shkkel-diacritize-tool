import org.languagetool.*;import org.languagetool.rules.*;
public class T{public static void main(String[] a)throws Exception{
var lt=new JLanguageTool(Languages.getLanguageForShortCode("ar"));
String[] s={"ذهبت الطالبات الى المدرسه","يجب الإهتمام بالصحه النفسيه ياشباب المستقبل","ان المهندسين يعملو في المشروع منذو سنه","حضر المهندسين الاجتماع أمس","لم يحضرون إلى الاجتماع","يجب الاهتمام بالصحة النفسية يا شباب المستقبل."};
for(String x:s){System.out.println("\n> "+x);for(RuleMatch m:lt.check(x)){var r=m.getSuggestedReplacements();System.out.println("  ["+x.substring(m.getFromPos(),m.getToPos())+"] "+m.getRule().getId()+" -> "+r.subList(0,Math.min(4,r.size())));}}}}
