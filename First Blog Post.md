Back in 2017, under some post on Facebook, a friend challenged me to see how an Irish election would have gone under first past the post. I told him to give me six months and a team of research assistants. Well it’s been closer to ten years, but in fairness I’ve only just got the team of research assistants (they are all called Claude[1](#footnote-1)). The results are in, so feel free to skip the throat-clearing and skim down to the map and link to an interactive at the end.

I thought I’d use the excuse to start up an occasional blog on whatever data analysis I feel like looking at. Probably starting off with more Irish electoral stuff, but anything else that takes my fancy as well. If that sounds like fun, sign up for emails. If you think I sound like Marge Simpson about potatoes, you know where the door is.

[Subscribe now](%%checkout_url%%)

[![Marge Simpson looking at a potato and saying "I just think they're neat"](https://substackcdn.com/image/fetch/$s_!4TxV!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2F9b6dd5fb-7f69-478e-b9f9-fa58a49577e9.jpeg "Marge Simpson looking at a potato and saying \"I just think they're neat\"")](https://substackcdn.com/image/fetch/$s_!4TxV!,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2F9b6dd5fb-7f69-478e-b9f9-fa58a49577e9.jpeg)

Mom what is it with you and transfer patterns?

## The background

The Irish system of proportional representation by single transferrable vote (PR-STV) is a much-beloved institution in Irish political life, surviving two attempts by Fianna Fáil to introduce the Westminster model of simple first past the post voting in 1959 and again in 1968. At a national level it is only otherwise used in Malta and the Australian senate, and Irish people have been so attached to the system for so long that it’s tempting to think of it as a purely Irish creation. 

But like that other great Irish institution, the county system, it also has its roots in British attempts to govern the country. Its first introduction was for local elections following the 1918 general election where Sinn Féin had swept a huge majority of seats on a minority of the vote. The idea was to take the wind out of SF sails by having a more proportional outcome and strengthen more moderate elements. Of course in the end, the War of Independence intervened and the Irish Free State ended up adopting the system whole heartedly for its national elections.

The attempts by FF to abolish PR-STV in the fifties and sixties were sold as a way of moving away from unstable coalitions and towards strong governments. Opponents characterised it as a recipe for permanent FF rule, given that party had been the largest party in the Dáil since 1932 (and would remain so until 2011). Their arguments won out, and in nearly sixty years there have been no substantive attempts to reform the electoral system[2](#footnote-2). 

## The challenge

So we’ve established there’s been no demand for anything like this in pushing sixty years. Still though. Why not?

Currently the Dáil has 43 constituencies. If we wanted to model a FPTP Dáil of 43 TDs it would be pretty easy - we’d just pick the poll-topper in each one[3](#footnote-3). If we want to do anything more sophisticated than that it gets tricky. How do you break down 43 multi-seat constituencies into 174 single-seat ones? How do you decide how that constituency level party shares splits by party at a finer-grained level? How do you account for strong personal votes beyond what you’d expect from party allegiances, or strong independents?

Let’s look at the seat geography first. We have a number of different levels of statistical reporting available via the Central Statistics Office (CSO). Relevant for this post, we have Local Electoral Area (LEAs, county council wards effectively, which elect city or county councillors). A nice thing to be able to do would be to convert each of these to a Dáil seat, apply some kind of swing from local elections to national ones and more or less be done with it. There are actually 166 of them, which is pretty close to our target number of seats. Unfortunately, they vary pretty massively in the number of constituents they represent - from just under 11,000 people in Ballinamore, Co. Leitrim to nearly 75,00 in North Inner City in Dublin. Dublin LEAs in particular are massive, with five over 55,000 constituents. Just using LEAs would lead to huge under-representation for Dublin[4](#footnote-4) in particular.

Enter the Electoral Division. This is the smallest administrative area on which data is published - there are 3,440 of them in the country. Currently constituencies have to be made up along ED lines and they also nest neatly within LEAs, which is convenient for vote modelling (below). The strategy then is to chunk up 3,440 EDs into 174 constituencies. The main principles were:

1. Contiguity was non-negotiable. Seat-generating algorithms which initially seemed to work quite well ended up having a weird patchwork of chunks spread across Offaly or Charleville ending up as a Kaliningrad style enclave of a Limerick seat. The number one rule was no disconnected parts of the constituency[5](#footnote-5).

2. Population balance. The target for each seat was 29,600 people (5.15 million people divided by 174 seats)[6](#footnote-6). This one was tricky mostly because some Dublin EDs are still very big. Blanchardstown-Blakestown has a population of 43,905 and with no smaller statistical geographies available, it just had to be its own seat. A few Dublin seats are therefore a bit bigger than I would like. At the other end of the scale, Kildare has just 20,321, so there is a ratio of just over 2:1 between biggest and largest seats. That’s a lot better than nearly 7:1 under the LEA model, but it’s a lot worse than say Westminster, where the current ratio for most seats is 1.1:1[7](#footnote-7) Mind you pre-2024 Westminster had much more variation, with 59,000 in Aberconwy and 188,000 in West Ham. So this model is not too bad by the standards of the last decade in the UK.

   [![](https://substackcdn.com/image/fetch/$s_!OE-f!,w_2400,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2Fa59cce2e-443e-43fd-b929-70f97b24bc5a_1905x885.png)](https://substackcdn.com/image/fetch/$s_!OE-f!,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2Fa59cce2e-443e-43fd-b929-70f97b24bc5a_1905x885.png)

   At last Leitrim’s reign of terror is over

3. Respecting urban boundaries. As towns in rural counties are naturally the biggest centres of population, it can be tempting to divide say Castlebar in three with other chunks of rural Mayo for a nice easy division. But that’s not how constituencies tend to be built, so I have tried to take a more intuitive approach where possible. Myself and Claude have gone over the top 50 towns in the country by population and the large majority are contained within one constituency - some exceptions include Dundalk (split in two as it is too big) and Swords where awkwardly sized EDs made it tricky.

4. County boundaries. Obviously Irish people love their counties, but like the real life Electoral Commission before me I just have not found it possible to neatly draw constituencies that always respect county boundaries. In some cases there are just natural border-spanning areas like Athlone (Westmeath and Roscommon), Blessington (Wicklow and Kildare) and Carrick-on-Shannon (Leitrim and Roscommon). There is the perennial issue of how intertwined Waterford City is with Kilkenny. Ultimately we ended up with some 30 constituencies that crossed county boundaries.

It took quite a few passes of different algorithms, and ultimately some manual moving things around, but ultimately we did get to a 174-seat solution that more or less respected the rules above (with the stated caveats).

Names were not always straightforward! The algorithm tried to call Macroom West Cork, which certainly wouldn’t please Reggie from the Blackrock Road. It also ended up doing some strange things like putting the town of Roscrea into the Thurles constituency but then renaming Newport to Roscrea. I’ve had a look through and tried to give sensible names throughout, but you may well see some dodgy assignments.

## The model

So once we have our relatively-population-balanced, relatively county-and-town-respectful constituencies, how do we decide who would win in each of them? The model is relatively complex, and is worth a post in and of itself, but the basics are:

1. A demographic model which tries to predict vote share for the parties based on the underlying demographics of the constituency. This is really interesting and will be the subject of another post, but the long and short is that it is only of moderate predictive value, so makes up only a small portion of the model

2. The larger part of the model takes the vote shares in the LEA(s) that make up the constituency for the latest local elections, then applies a swing to ensure that the national vote shares for each party match the real national first preference votes in the last general.

3. Independents are split into top independent and other independents to account for areas where there was more than one independent

4. Strong personal votes (independents like Michael Lowry or strong party figures such as Micheál Martin) were identified by looking at residuals from the demographic model against actual results in the general. These figures then had special modifiers to ensure their real life strength was replicated beyond what you would expect from local election votes for their parties. For independents a certain amount of concentration of their vote was assumed (e.g. Michael Healy-Rae achieved 24% of real life first preference votes in Kerry in 2024. Presumably by choosing his _best_ Kerry constituency he would outperform that).

It’s messy and there are a lot of potential choices to make. In particular how independents are handled can make a big difference. Some versions of the model saw almost no independents elected, others saw even more than are currently in the Dáil. I think the version we used in the end is about fair. 

## The results

Well, what does it all look like? Here’s the map (click on it to go to an interactive version where you can see detail on each constituency and zoom in and out):

[![](https://substackcdn.com/image/fetch/$s_!rxny!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2F8c8d15e4-6e1d-4639-9c14-6b8821744655_2340x1585.png)](http://interactives.baldo.ie/ireland-fptp)

Click through to see the full interactive map

Two things immediately jump out:

1. The three big parties completely dominate. Between them, Fianna Fáil, Fine Gael and Sinn Féin have 160 of the 174 available Dáil seats. This compares to 125 in the current system. The remaining seats are mostly independents (eight) with three Independent Ireland TDs being returned along with one Labour, one Social Democrat and Peadar Tóibín for Aontú. It’s no surprise - FPTP is just naturally a system that benefits larger parties at the cost of smaller ones without strong regional bases. Clearly the natural outcome here would be a FF-FG coalition with no need for independents or any small party. Combined they would have a very hefty majority of 44 seats, blowing out of the water Jack Lynch’s 20 seat landslide majority of 1977. 

2. More interestingly, Fianna Fáil drop from a clear first place (48 to Sinn Féin’s 39) to third place (51 seats to Fine Gael’s 56). This is a little sensitive to some of the parameters used to build the model, but it seems consistent at least that FF never end up with the kind of 10-seat lead they did in the real life general election. The reason seems to be that FF votes come out as being less locally concentrated than other parties. SF are the opposite, with high concentration of vote share in Donegal (where they sweep the board), Cavan, Monaghan and North Dublin City. 

The value of this local concentration can be seen in the comparative success of Independent Ireland (II). Where Labour and the Social Democrats are all but wiped out, II retain three of their four seats, due to the strong local concentration of their vote share in places like West Cork (Michael Collins) & Roscommon (Michael Fitzmaurice). With a vote share of just 4% they have three times as many TDs as Labour (5%) or the SDs (also 5%). This is just another quirk of FPTP as a system and can be seen in the extreme in Westminster with the SNP. In 2019 they achieved 48 seats off the back of 4% of the national vote, compared to just 11 for the Liberal Democrats who won nearly 12% of the vote.

In a similar vein regional independents with strong personal votes also performed well in the model. While half of independents lose their seats in this simulation, there are still many strong performances, including Michael Lowry in Thurles, Brian Stanley in Portlaoise, and of course Michael Healy-Rae in Killarney[8](#footnote-8). One interesting quirk of the model was its strong insistence across iterations that there should be an independent in Sandyford, where there is currently no independent TD. However, Michael Fleming, a local councillor, performed strongly in the general, losing out to the SD’s Sinéad Gibney for the fourth seat in Dublin Rathdown on the last count. The model seems to reckon the concentration of his votes in Sandyford in particular, and the strength of the independent vote in the local elections here, means he’d have juice in a FPTP general election. All other independent seats assigned by the model are clearly to named high profile current TDs, but I’ve left this in in the interests of respecting the process.

You would expect if this was a real life change in electoral system there would be (even more) heavy pressure on Labour and SDs to merge to avoid splitting that centre left vote, while parties would also be more careful about where they put up candidates. Some kind of reciprocal agreements between parties like the Greens, Labour etc could lead to more effective consolidation of their voter base. But the odds would still be heavily stacked against them.

[![](https://substackcdn.com/image/fetch/$s_!lGH6!,w_1456,c_limit,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2F05ea183c-6bfa-4a5a-8197-ca206459f3e6_281x395.png)](https://substackcdn.com/image/fetch/$s_!lGH6!,f_auto,q_auto:good,fl_progressive:steep/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fpublic%2Fimages%2F05ea183c-6bfa-4a5a-8197-ca206459f3e6_281x395.png)

Will we still get John Bowman giving historical perspective on the 15th count in Kildare North? Will we fuck.

Worst of all, worse than the crushing of small parties and the loss of representation for minority views, you’d lose the joy of Irish electoral TV coverage. [One shit-stirrer tried to have a go at “the counts” after the last election](https://www.irishtimes.com/opinion/2024/11/29/as-if-the-election-campaign-wasnt-tedious-enough-brace-yourself-for-the-counts/), describing them as “an amateur production put on for the benefit and enjoyment of the actors rather than the audience”. Well this member of the audience loves the drama. No more _“Boxer Moran is 1,200 behind on first preferences but the Sinn Féin surplus should break 60/40 his way - does he have the legs?”_ or _“McConalogue needs 40% of Pringle’s transfers to hold - historically independent-to-FF transfer rates in Donegal run about 35%, so it’s knife-edge”_? I’d as soon sell Croke Park’s naming rights to the British Navy. So thank God and the dead generations from which we receive our old tradition of nationhood for PR-STV.

## Next up

I’d like to see how this plays out in an NI context and we could imagine what an all-Ireland parliament might look like, both under FPTP and PR-STV. I’d also be interested in seeing how this would have worked with historical data, although changing electoral boundaries might make this difficult as old files are not necessarily available. I’ll probably put up a post some time with more detail about the demographic model as it is quite interesting in its own right (which party’s vote share is easiest to predict from demographics alone? Answers on a postcard).

Beyond that, I’d also like to look at transfer patterns over time and really just whatever comes into my head. Any ideas for other areas to look into also gratefully received. Go raibh maith agaibh!

[Subscribe now](%%checkout_url%%)

[Share The Tally](https://teaili.substack.com/?utm_source=substack\&utm_medium=email\&utm_content=share\&action=share)

[1](#footnote-anchor-1)

I designed the model, the AI wrote the code and algorithms. I wrote this article the old-fashioned way.

[2](#footnote-anchor-2)

The voting age was reduced in 1972, but no changes to the mechanics of elections.

[3](#footnote-anchor-3)

Albeit you would end up with some of these TDs representing larger or smaller populations depending on whether it was a 3-, 4-, or 5-seater constituency.

[4](#footnote-anchor-4)

“What harm, HA?” says you. Humour me, the Jackeens might be reading.

[5](#footnote-anchor-5)

If you zoom in on the map you’ll see that this is pushed pretty close in some cases but strictly speaking they are all connected. Bar the islands. Obviously. 

[6](#footnote-anchor-6)

I was surprised by how close this was to the constitutional limit of 30,000. Michael McDowell has started a campaign recently to limit the number of TDs growing with population size, but I can’t imagine this government is too ginned up about a potential electoral reform referendum campaign.

[7](#footnote-anchor-7)

This excludes protected island constituencies which have much smaller populations than mainland constituencies, but excluding those, it is 

[8](#footnote-anchor-8)

Danny loses out to FF in Castleisland.
